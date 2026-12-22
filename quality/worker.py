"""Bounded CPU scoring worker using known media IDs and the existing private resolver."""
import argparse,contextlib,io,json,os,re,shutil,sqlite3,subprocess,tempfile,time
from pathlib import Path
from urllib.parse import urlsplit,urljoin
import httpx
from PIL import Image,ImageOps
from app.quality_store import initialize,QualityStore
from .runtime import PopCornQuality
def allowed(url):
 p=urlsplit(url);h=p.hostname or ''
 return p.scheme=='https' and not p.username and not p.password and not p.port and (h=='huggingface.co' or h.endswith('.huggingface.co') or h.endswith('.hf.co'))
def known_media(ident,threads,yappy):
 for path in (threads,yappy):
  db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True,timeout=5);db.row_factory=sqlite3.Row
  try:row=db.execute('select * from media where opaque=?',(ident,)).fetchone()
  finally:db.close()
  if row:return dict(row)
 raise ValueError('unknown_media')
def download(client,url,path,limit):
 for _ in range(6):
  if not allowed(url):raise ValueError('invalid_origin')
  with client.stream('GET',url,headers={'Accept-Encoding':'identity'}) as response:
   if response.status_code in (301,302,303,307,308):url=urljoin(url,response.headers.get('location',''));continue
   response.raise_for_status()
   if int(response.headers.get('content-length','0'))>limit:raise ValueError('size_limit')
   total=0
   with path.open('wb') as f:
    for chunk in response.iter_bytes(65536):
     total+=len(chunk)
     if total>limit:raise ValueError('size_limit')
     f.write(chunk)
   if total==0:raise ValueError('empty_media')
   return
 raise ValueError('redirect_limit')
def frames(path,duration):
 if not duration or not 0<float(duration)<86400:raise ValueError('invalid_duration')
 for portion in (.15,.5,.85):
  result=subprocess.run(['ffmpeg','-v','error','-threads','1','-ss',str(float(duration)*portion),'-i',str(path),'-frames:v','1','-f','image2pipe','-vcodec','png','-threads','1','-'],capture_output=True,timeout=35,check=True)
  with Image.open(io.BytesIO(result.stdout)) as image:yield ImageOps.exif_transpose(image).convert('RGB').copy()
def run(a):
 runtime=PopCornQuality(a.model);version=runtime.config['checkpoint_sha256'];initialize(a.db,version);store=QualityStore(a.db,version)
 with store.db() as db,db:db.execute("update quality_jobs set state='queued',updated=? where state='working' and model_sha=?",(time.time(),version))
 resolver=httpx.Client(transport=httpx.HTTPTransport(uds=str(a.socket)),timeout=30);client=httpx.Client(timeout=httpx.Timeout(45,connect=10),follow_redirects=False)
 processed=0
 try:
  while True:
   with store.db() as db,db:
    job=db.execute("select * from quality_jobs where model_sha=? and state in ('queued','failed') and attempts<3 and due<=? order by created limit 1",(version,time.time())).fetchone()
    if job:db.execute("update quality_jobs set state='working',attempts=attempts+1,updated=? where media_id=? and model_sha=?",(time.time(),job['media_id'],version))
   if not job:
    if a.once:return
    time.sleep(3);continue
   ident=job['media_id']
   try:
    if shutil.disk_usage(a.db.parent).free<2*1024**3:raise ValueError('disk_reserve')
    row=known_media(ident,a.threads,a.yappy);video=row['kind']=='video'
    response=resolver.post('http://resolver/resolve',json={'id':ident});response.raise_for_status();url=response.json()['url']
    with tempfile.TemporaryDirectory(prefix='popcorn-quality-') as temporary:
     path=Path(temporary)/('input.mp4' if video else 'input.img');download(client,url,path,(64 if video else 16)*1024**2)
     if video:result=runtime.score(frames(path,row.get('duration')))
     else:
      with Image.open(path) as image:result=runtime.score([image])
    result['kind']=row['kind'];now=time.time()
    with store.db() as db,db:
     db.execute('insert or replace into quality_scores values(?,?,?,?,?,?)',(ident,version,result['score'],result['brisque'],json.dumps(result),now));db.execute("update quality_jobs set state='done',error=NULL,updated=? where media_id=? and model_sha=?",(now,ident,version))
    print(json.dumps({'scored':ident,'kind':row['kind'],'score':round(result['score'],2)}),flush=True)
   except Exception as error:
    # Never print signed URLs or exception request headers.
    reason=str(error) if isinstance(error,ValueError) and str(error) in ('size_limit','disk_reserve','unknown_media','invalid_duration') else type(error).__name__
    with store.db() as db,db:db.execute("update quality_jobs set state='failed',error=?,due=?,updated=? where media_id=? and model_sha=?",(reason,time.time()+21600,time.time(),ident,version))
    print(json.dumps({'failed':ident,'reason':reason}),flush=True)
   processed+=1
   if a.max_jobs and processed>=a.max_jobs:return
   time.sleep(1)
 finally:resolver.close();client.close()
def main():
 p=argparse.ArgumentParser();p.add_argument('--model',type=Path,required=True);p.add_argument('--db',type=Path,required=True);p.add_argument('--threads',type=Path,required=True);p.add_argument('--yappy',type=Path,required=True);p.add_argument('--socket',type=Path,default=Path('/run/popcorn-resolver/resolve.sock'));p.add_argument('--once',action='store_true');p.add_argument('--max-jobs',type=int);a=p.parse_args();run(a)
if __name__=='__main__':main()
