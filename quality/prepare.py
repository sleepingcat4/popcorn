"""Create a bounded, local training sample; read HF only and preserve all source files."""
import argparse,collections,concurrent.futures,hashlib,io,json,os,random,shutil,sqlite3,subprocess,time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageEnhance,ImageFilter,ImageOps
from huggingface_hub import HfApi,hf_hub_download
from .brisque import Brisque,group_split
Image.MAX_IMAGE_PIXELS=40_000_000
THREADS='teamsleeping/Threads-200K';YAPPY='teamsleeping/Yappy-100K'
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def field(v,key):return v.get(key) if isinstance(v,dict) else getattr(v,key,None)
def select_sources(index,yappy,images,videos,seed):
 db=sqlite3.connect('file:'+str(index/'catalog.sqlite3')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
 revision=json.loads((index/'manifest.json').read_text())['revision']
 def ordered(rows):return sorted(rows,key=lambda r:hashlib.sha256((str(seed)+':'+r['opaque']).encode()).hexdigest())
 selected=[];categories=[r[0] for r in db.execute("select distinct category from media where kind='image' and category!='general'")]
 per=min(32,images//max(1,len(categories)+1))
 for category in categories:
  selected.extend(ordered(db.execute("select opaque,path,category from media where kind='image' and category=?",(category,)).fetchall())[:per])
 remaining=max(0,images-len(selected));selected.extend(ordered(db.execute("select opaque,path,category from media where kind='image' and category='general'").fetchall())[:remaining])
 result=[{**dict(r),'repo':THREADS,'revision':revision,'kind':'image'} for r in selected]
 rows=ordered(db.execute("select opaque,path,category,duration from media where kind='video' and duration between 5 and 60 and width>=224 and height>=224").fetchall())
 result.extend({**dict(r),'repo':THREADS,'revision':revision,'kind':'video'} for r in rows[:videos//2*4]);db.close()
 if yappy.is_file():
  db=sqlite3.connect('file:'+str(yappy)+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
  rows=ordered(db.execute("select opaque,path,category,duration,revision from media where duration between 5 and 60 and width>=224 and height>=224").fetchall());result.extend({**dict(r),'repo':YAPPY,'kind':'video'} for r in rows[:(videos-videos//2)*4]);db.close()
 return result
def distortions(patch,rng):
 yield 'original',patch,[0,0,0,0],{}
 radius=rng.uniform(1,3.8);yield 'blur',patch.filter(ImageFilter.GaussianBlur(radius)),[1,0,0,0],{'radius':radius}
 sigma=rng.uniform(7,28);noise=np.random.default_rng(rng.randrange(2**32)).normal(0,sigma,(*np.asarray(patch).shape,));array=np.clip(np.asarray(patch).astype(np.float32)+noise,0,255).astype(np.uint8)
 yield 'noise',Image.fromarray(array),[0,1,0,0],{'sigma':sigma}
 quality=rng.randint(8,38);buffer=io.BytesIO();patch.save(buffer,format='JPEG',quality=quality);buffer.seek(0)
 with Image.open(buffer) as compressed:yield 'compression',compressed.convert('RGB').copy(),[0,0,1,0],{'jpeg_quality':quality}
 for name,factor in [('dark',rng.uniform(.2,.48)),('bright',rng.uniform(1.7,2.7))]:
  yield name,ImageEnhance.Brightness(patch).enhance(factor),[0,0,0,1],{'factor':factor}
def native_patch(image):
 image=ImageOps.exif_transpose(image).convert('RGB');w,h=image.size
 if min(w,h)<224:raise ValueError('Image smaller than native training patch')
 left=(w-224)//2;top=(h-224)//2
 return image.crop((left,top,left+224,top+224))
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('quality/data/pilot-v1'));p.add_argument('--index',type=Path,default=Path('data/index'));p.add_argument('--yappy',type=Path,default=Path('data/yappy/catalog.sqlite3'));p.add_argument('--assets',type=Path,default=Path('quality/assets'));p.add_argument('--images',type=int,default=384);p.add_argument('--videos',type=int,default=64);p.add_argument('--seed',type=int,default=17);a=p.parse_args()
 if min(a.images,a.videos)<0:raise ValueError('Counts must be nonnegative')
 a.root.mkdir(parents=True,exist_ok=True)
 if (a.root/'manifest.jsonl').exists():raise RuntimeError('Existing prepared data is preserved; use a new root')
 cv2.setNumThreads(2);score=Brisque(a.assets);api=HfApi();candidates=select_sources(a.index,a.yappy,a.images,a.videos,a.seed)
 grouped=collections.defaultdict(list)
 for row in candidates:grouped[(row['repo'],row['revision'])].append(row)
 eligible=[]
 for (repo,revision),rows in grouped.items():
  infos={}
  for start in range(0,len(rows),100):infos.update({i.path:i for i in api.get_paths_info(repo,[r['path'] for r in rows[start:start+100]],repo_type='dataset',revision=revision)})
  for row in rows:
   info=infos.get(row['path']);limit=8*1024**2 if row['kind']=='image' else 24*1024**2
   if info is not None and 0<getattr(info,'size',0)<=limit:eligible.append({**row,'bytes':info.size,'sha256':field(getattr(info,'lfs',None),'sha256')})
 # Limit each source's video contribution, after checking object sizes.
 videos=collections.Counter();chosen=[]
 for row in eligible:
  if row['kind']=='video':
   limit=a.videos//2 if row['repo']==THREADS else a.videos-a.videos//2
   if videos[row['repo']]>=limit:continue
   videos[row['repo']]+=1
  chosen.append(row)
 cache=a.root/'hf-cache';patches=a.root/'patches';patches.mkdir();rng=random.Random(a.seed);seen=set();counts=collections.Counter();skips=[];started=time.time()
 def fetch(row):
  if shutil.disk_usage(a.root).free<8*1024**3:raise RuntimeError('8 GiB local disk reserve reached')
  path=Path(hf_hub_download(row['repo'],row['path'],repo_type='dataset',revision=row['revision'],cache_dir=str(cache)))
  digest=sha(path)
  if path.stat().st_size!=row['bytes'] or (row['sha256'] and digest!=row['sha256']):raise ValueError('Source integrity mismatch')
  return row,path,digest
 with (a.root/'manifest.jsonl').open('w') as manifest,(a.root/'sources.jsonl').open('w') as sources:
  os.chmod(a.root/'manifest.jsonl',0o600);os.chmod(a.root/'sources.jsonl',0o600)
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   for row,path,digest in pool.map(fetch,chosen):
    if digest in seen:continue
    seen.add(digest);split=group_split(digest,a.seed);frames=[]
    try:
     if row['kind']=='image':
      with Image.open(path) as image:frames=[native_patch(image)]
     else:
      for fraction in (.3,.7):
       command=['ffmpeg','-v','error','-threads','1','-ss',str(float(row['duration'])*fraction),'-i',str(path),'-frames:v','1','-f','image2pipe','-vcodec','png','-threads','1','-']
       result=subprocess.run(command,capture_output=True,check=True,timeout=45)
       with Image.open(io.BytesIO(result.stdout)) as frame:frames.append(native_patch(frame))
     groups_added=0
     for frame_index,patch in enumerate(frames):
      for variant,image,aux,settings in distortions(patch,rng):
       try:raw=score.score(image)
       except (ValueError,cv2.error):counts['invalid_brisque']+=1;continue
       name=digest[:24]+f'-{frame_index}-{variant}.png';image.save(patches/name)
       record={'group':digest,'split':split,'patch':str(Path('patches')/name),'variant':variant,'frame':frame_index,'kind':row['kind'],'repo':row['repo'],'raw_brisque':raw,'target_quality':1-min(100,max(0,raw))/100,'synthetic_labels':aux,'settings':settings}
       manifest.write(json.dumps(record)+'\n');counts[split]+=1;groups_added+=1
     counts['source_'+row['kind']]+=1;sources.write(json.dumps({**row,'local_cache':str(path),'content_sha256':digest,'split':split,'examples':groups_added},ensure_ascii=False)+'\n');manifest.flush();sources.flush()
     if (counts['source_image']+counts['source_video'])%16==0:print(json.dumps({'sources':counts['source_image']+counts['source_video'],'examples':sum(counts[s] for s in ('train','val','test')),'seconds':round(time.time()-started)}),flush=True)
    except (ValueError,OSError,subprocess.SubprocessError) as error:skips.append({'id':row['opaque'],'error':type(error).__name__})
 summary={'seed':a.seed,'requested_images':a.images,'requested_videos':a.videos,'counts':dict(counts),'skipped':skips,'seconds':time.time()-started,'source_split':'80/10/10 by original media content hash; all frames/variants stay together','labels':'BRISQUE pseudo-quality and known synthetic augmentations, not human ratings','patch_size':224,'source_files_preserved':True}
 (a.root/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
