"""Root-managed incremental HF-only indexer. No video downloads; no website scraping."""
import gzip,io,argparse,concurrent.futures,datetime,hashlib,json,math,os,re,shutil,sqlite3,time
from pathlib import Path
from huggingface_hub import HfApi,hf_hub_download,get_token
REPO='teamsleeping/Pinterest-100K'
SHARD=re.compile(r'metadata/batch-\d{8}\.jsonl\.gz')
MEDIA=re.compile(r'images-\d{5}/[a-f0-9]{32}\.(?:jpg|jpeg|png|webp|avif|gif)')
def create(db):
 db.executescript('''
 CREATE TABLE IF NOT EXISTS media(id INTEGER PRIMARY KEY,opaque TEXT UNIQUE,source_id TEXT UNIQUE,path TEXT UNIQUE,sha256 TEXT UNIQUE,revision TEXT,kind TEXT,caption TEXT,category TEXT,width INTEGER,height INTEGER,duration REAL,published TEXT,length INTEGER,likes INTEGER);
 CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(caption,category,tokenize='unicode61 remove_diacritics 2',prefix='2 3 4');
 CREATE VIRTUAL TABLE IF NOT EXISTS vocab USING fts5vocab(search,'row');
 CREATE TABLE IF NOT EXISTS batches(path TEXT PRIMARY KEY,blob TEXT,revision TEXT,records INTEGER,indexed INTEGER,processed REAL);
 CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY,value TEXT);
 CREATE INDEX IF NOT EXISTS media_published ON media(published DESC,opaque);
 CREATE INDEX IF NOT EXISTS media_likes ON media(likes DESC,opaque);
 CREATE INDEX IF NOT EXISTS media_category ON media(category);
 ''');db.commit()
def initialize(root):
 root=Path(root);root.mkdir(parents=True,exist_ok=True)
 db=sqlite3.connect(root/'catalog.sqlite3',timeout=30);db.row_factory=sqlite3.Row;create(db)
 os.chmod(root/'catalog.sqlite3',0o640);return db
def integer(value):
 try:return max(0,int(value)) if value is not None else None
 except (TypeError,ValueError,OverflowError):return None
def normalize(row,revision):
 ident=row.get('id');path=row.get('path');image=row.get('image') or {};sha=image.get('sha256');size=image.get('bytes')
 if not isinstance(ident,str) or not re.fullmatch('[A-Za-z0-9_-]{1,100}',ident):raise ValueError('Invalid source ID')
 if not isinstance(path,str) or not MEDIA.fullmatch(path):raise ValueError('Invalid media path')
 if not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{64}',sha) or not isinstance(size,int) or size<=0:raise ValueError('Missing content integrity metadata')
 if not re.fullmatch('[a-f0-9]{40}',revision):raise ValueError('Unpinned source revision')
 meta=row.get('source_metadata') or {};texts=[]
 for key in ('title','description','alt_text','seo_title','seo_description','grid_title','grid_description'):
  value=meta.get(key)
  if isinstance(value,str) and value.strip() and value.strip() not in texts:texts.append(value.strip())
 caption=' · '.join(texts)[:8000];category=row.get('category') or 'general'
 if not isinstance(category,str) or not re.fullmatch('[a-z][a-z0-9_-]{0,79}',category):category='general'
 published=''
 try:published=datetime.datetime.fromisoformat(str(meta.get('created_at') or '').replace('Z','+00:00')).astimezone(datetime.timezone.utc).isoformat()
 except (ValueError,TypeError):pass
 return {'opaque':hashlib.sha256(('pinterest:'+ident).encode()).hexdigest()[:24],'source_id':ident,'path':path,'sha256':sha,'revision':revision,'kind':'image','caption':caption,'category':category,'width':integer(image.get('width')),'height':integer(image.get('height')),'duration':None,'published':published,'length':len(caption.split()),'likes':0}
def add_batch(db,path,blob,revision,rows):
 """Commit each fully verified metadata/video batch atomically; preserve existing IDs/hashes."""
 prior=db.execute('select blob from batches where path=?',(path,)).fetchone()
 if prior:
  if prior[0]!=blob:raise ValueError('Previously indexed immutable shard changed')
  return 0
 added=0
 with db:
  for row in rows:
   r=normalize(row,revision);keys=list(r)
   existing=db.execute('select sha256 from media where source_id=?',(r['source_id'],)).fetchone()
   if existing and existing[0]!=r['sha256']:raise ValueError('Source ID content changed')
   cur=db.execute('insert or ignore into media('+','.join(keys)+') values('+','.join('?'*len(keys))+')',tuple(r.values()))
   if cur.rowcount:
    db.execute('insert into search(rowid,caption,category) values(?,?,?)',(cur.lastrowid,r['caption'],r['category']));added+=1
  db.execute('insert into batches values(?,?,?,?,?,?)',(path,blob,revision,len(rows),added,time.time()))
 return added
def field(value,key):return value.get(key) if isinstance(value,dict) else getattr(value,key,None)
def shards(api,revision):
 return sorted((x for x in api.list_repo_tree(REPO,repo_type='dataset',revision=revision,path_in_repo='metadata') if SHARD.fullmatch(x.path)),key=lambda x:x.path)
def verify_media(api,rows,revision):
 paths=list(dict.fromkeys(row['path'] for row in rows))
 found={}
 for start in range(0,len(paths),200):
  found.update({info.path:info for info in api.get_paths_info(REPO,paths[start:start+200],repo_type='dataset',revision=revision)})
 for row in rows:
  info=found.get(row['path']);lfs=getattr(info,'lfs',None)
  if info is None or getattr(info,'size',None)!=row['image']['bytes'] or field(lfs,'sha256')!=row['image']['sha256']:raise ValueError('Uploaded video missing or checksum differs; batch deferred')
def refresh(root,token,workers=2,max_batches=None):
 root=Path(root)
 if shutil.disk_usage(root).free<2*1024**3+128*1024**2:raise RuntimeError('Disk reserve reached; keeping current index')
 api=HfApi(token=token);revision=api.dataset_info(REPO).sha
 if not re.fullmatch('[a-f0-9]{40}',revision):raise ValueError('Invalid HF commit')
 db=initialize(root);known=dict(db.execute('select path,blob from batches'));pending=[]
 try:
  previous=db.execute("select value from state where key='refresh'").fetchone()
  previous=json.loads(previous[0]) if previous else {}
  if previous.get('revision')==revision and not previous.get('pending_shards'):
   previous['last_checked']=time.time()
   with db:db.execute('insert or replace into state values(?,?)',('refresh',json.dumps(previous)))
   print(json.dumps(previous),flush=True);return previous
  for info in shards(api,revision):
   if info.path in known:
    if known[info.path]!=info.blob_id:raise ValueError('Previously indexed shard was replaced; preserving current collection')
   else:pending.append(info)
  remaining=max(0,len(pending)-(max_batches if max_batches is not None else len(pending)))
  if max_batches is not None:pending=pending[:max_batches]
  cache=root/'cache';cache.mkdir(mode=0o700,exist_ok=True)
  def load(info):
   if shutil.disk_usage(root).free<2*1024**3+128*1024**2:raise RuntimeError('Disk reserve reached; keeping current index')
   if info.size>64*1024**2:raise ValueError('Metadata shard exceeds 64 MiB limit')
   file=Path(hf_hub_download(REPO,info.path,repo_type='dataset',revision=revision,token=token,cache_dir=str(cache)))
   data=file.read_bytes();lfs=getattr(info,'lfs',None)
   actual=hashlib.sha256(data).hexdigest() if lfs else hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
   if actual!=(field(lfs,'sha256') if lfs else info.blob_id):raise ValueError('Metadata integrity check failed')
   rows=[];expanded=0
   with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
    for line in stream:
     expanded+=len(line)
     if expanded>128*1024**2 or len(line)>2*1024**2 or len(rows)>=10000:raise ValueError('Expanded metadata limit exceeded')
     if line.strip():rows.append(json.loads(line))
   if len(rows)>10000:raise ValueError('Excessive metadata rows')
   for row in rows:normalize(row,revision)
   verify_media(api,rows,revision);time.sleep(.5)
   return info,rows
  # Keep only `workers` requests/results in flight, not an eager future for every shard.
  with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
   iterator=iter(pending);tasks=[]
   for _ in range(workers):
    info=next(iterator,None)
    if info is not None:tasks.append(pool.submit(load,info))
   try:
    while tasks:
     info,rows=tasks.pop(0).result()
     if shutil.disk_usage(root).free<2*1024**3+128*1024**2:raise RuntimeError('Disk reserve reached; keeping current index')
     n=add_batch(db,info.path,info.blob_id,revision,rows)
     print(json.dumps({'batch':info.path,'added':n,'indexed':db.execute('select count(*) from media').fetchone()[0]}),flush=True)
     info=next(iterator,None)
     if info is not None:tasks.append(pool.submit(load,info))
   finally:
    for task in tasks:task.cancel()
  status={'last_checked':time.time(),'revision':revision,'target':100000,'indexed':db.execute('select count(*) from media').fetchone()[0],'pending_shards':remaining}
  with db:db.execute('insert or replace into state values(?,?)',('refresh',json.dumps(status)))
  print(json.dumps(status),flush=True);return status
 finally:db.close()
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--workers',type=int,default=2,choices=[1,2,3,4]);p.add_argument('--max-batches',type=int);a=p.parse_args();a.root.mkdir(parents=True,exist_ok=True)
 credential=os.environ.get('CREDENTIALS_DIRECTORY');token=(Path(credential)/'hf-token').read_text().strip() if credential else get_token()
 if not token:raise RuntimeError('An existing authorized HF login is required')
 refresh(a.root,token,a.workers,a.max_batches)
if __name__=='__main__':main()
