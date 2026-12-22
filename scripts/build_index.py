"""Download metadata only and build an immutable MARISA posting index plus SQLite catalog."""
import argparse,collections,hashlib,json,math,os,re,sqlite3,struct,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import marisa_trie
from huggingface_hub import HfApi,hf_hub_download
from app.common import REPO,tokenize,valid_media_path

def schema(db):
 db.executescript('''PRAGMA journal_mode=WAL;
 CREATE TABLE media(id INTEGER PRIMARY KEY,opaque TEXT UNIQUE,path TEXT UNIQUE,kind TEXT,caption TEXT,author TEXT,category TEXT,width INTEGER,height INTEGER,duration REAL,published TEXT,source_url TEXT,length INTEGER,likes INTEGER);
 CREATE TABLE postings(term TEXT,doc INTEGER,tf INTEGER,PRIMARY KEY(term,doc)) WITHOUT ROWID;
 CREATE INDEX media_kind ON media(kind);
 CREATE INDEX media_category ON media(category);
 ''')
def normalize(row):
 path=row.get('path')
 if not valid_media_path(path):return None
 author=row.get('author') or {};name=str(author.get('username') or '')[:100]
 caption=str(row.get('text') or row.get('caption') or '')[:8000];category=str(row.get('source_category') or 'general')[:80]
 kind='video' if path.split('/')[0].startswith('videos') else 'image'
 duration=row.get('duration') or row.get('duration_seconds')
 if isinstance(duration,dict):duration=duration.get('value')
 try:duration=float(duration) if duration else None
 except (ValueError,TypeError):duration=None
 source=row.get('url') or '';source=source if source.startswith(('https://www.threads.com/','https://www.threads.net/','https://threads.net/','https://threads.com/')) else ''
 def integer(value):
  try:return max(0,int(value)) if value is not None else None
  except (ValueError,TypeError):return None
 return {'opaque':hashlib.sha256(path.encode()).hexdigest()[:24],'path':path,'kind':kind,'caption':caption,'author':name,'category':category,'width':integer(row.get('width')),'height':integer(row.get('height')),'duration':duration,'published':str(row.get('published_at') or '')[:40],'source_url':source,'likes':integer(row.get('like_count')) or 0}

def add(db,row):
 r=normalize(row)
 if not r:return False
 terms=collections.Counter(tokenize(r['caption']+' '+r['author']+' '+r['category']))
 # Boost literal creator/category matches without adding inferred visual labels.
 for word in tokenize(r['author']+' '+r['category']):terms[word]+=2
 length=sum(terms.values());values=[r[k] for k in ('opaque','path','kind','caption','author','category','width','height','duration','published','source_url')]
 cur=db.execute('insert or ignore into media(opaque,path,kind,caption,author,category,width,height,duration,published,source_url,length,likes) values(?,?,?,?,?,?,?,?,?,?,?,?,?)',(*values,length,r['likes']))
 if not cur.rowcount:return False
 db.executemany('insert into postings values(?,?,?)',((r['kind']+'|'+term,cur.lastrowid,min(tf,65535)) for term,tf in terms.items()));return True

def finish(db,out,revision,files):
 db.commit();count=db.execute('select count(*) from media').fetchone()[0];average=db.execute('select avg(length) from media').fetchone()[0] or 1
 entries=[];offset=0
 with (out/'postings.bin').open('wb') as stream:
  current=None;start=0;number=0
  for term,doc,tf in db.execute('select term,doc,tf from postings order by term,doc'):
   if current is not None and term!=current:entries.append((current,(start,number)));start=offset;number=0
   current=term;stream.write(struct.pack('<IH',doc,tf));number+=1;offset+=6
  if current is not None:entries.append((current,(start,number)))
 trie=marisa_trie.RecordTrie('<QI',entries);trie.save(str(out/'terms.marisa'))
 kinds=dict(db.execute('select kind,count(*) from media group by kind'));categories=dict(db.execute('select category,count(*) from media group by category order by count(*) desc'))
 manifest={'version':1,'repository':REPO,'revision':revision,'total':count,'counts':kinds,'categories':categories,'average_length':average,'average_lengths':dict(db.execute('select kind,avg(length) from media group by kind')),'terms':len(trie),'metadata_files':files,'built_at':time.time()}
 (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2));db.execute('pragma wal_checkpoint(truncate)');db.close();print(json.dumps(manifest,ensure_ascii=False),flush=True)

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--metadata-dir',type=Path);p.add_argument('--revision');a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
 if (out/'catalog.sqlite3').exists():raise RuntimeError('Use a new output directory; existing indexes are never overwritten')
 db=sqlite3.connect(out/'catalog.sqlite3');schema(db)
 if a.metadata_dir:
  files=list(a.metadata_dir.glob('*.jsonl'));revision=a.revision or 'fixture'
 else:
  api=HfApi();revision=a.revision or api.dataset_info(REPO).sha
  folders=[item.path for item in api.list_repo_tree(REPO,repo_type='dataset',revision=revision) if re.fullmatch(r'(?:photos|videos)(?:-[a-z]+)?-\d{5}',item.path)]
  remote=[folder+'/metadata.jsonl' for folder in folders];info=api.get_paths_info(REPO,remote,repo_type='dataset',revision=revision)
  available={item.path for item in info}
  if set(remote)!=available:raise RuntimeError('Missing source metadata folder; refusing an incomplete index')
  files=[]
  for name in remote:
   files.append(Path(hf_hub_download(REPO,name,repo_type='dataset',revision=revision,cache_dir=str(out.parent/'.metadata-cache'))))
   print('metadata_ready',name,flush=True)
 seen=0
 for path in files:
  with path.open(encoding='utf-8') as f:
   for line in f:
    if not line.strip():continue
    seen+=add(db,json.loads(line))
    if seen and seen%1000==0:db.commit()
  db.commit();print('indexed',seen,flush=True)
 finish(db,out,revision,[str(f.name) if a.metadata_dir else folders[i]+'/metadata.jsonl' for i,f in enumerate(files)])
if __name__=='__main__':main()
