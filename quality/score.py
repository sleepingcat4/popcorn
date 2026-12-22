"""Local BRISQUE + learned patch-quality scoring; optional PopCorn-only sidecar DB."""
import argparse,hashlib,io,json,sqlite3,subprocess,time
from pathlib import Path
import cv2,numpy as np,torch
from PIL import Image,ImageOps
from torchvision.transforms import v2
from .brisque import Brisque
from .model import QualityNet
def patches(image):
 image=ImageOps.exif_transpose(image).convert('RGB');w,h=image.size
 if min(w,h)<224:raise ValueError('Native-resolution scoring requires at least 224 pixels per side')
 seen=set();result=[]
 for x,y in [(.5,.5),(.25,.25),(.75,.25),(.25,.75),(.75,.75)]:
  left=min(w-224,max(0,round(w*x)-112));top=min(h-224,max(0,round(h*y)-112))
  if (left,top) not in seen:seen.add((left,top));result.append(image.crop((left,top,left+224,top+224)))
 return result
def load_model(checkpoint,device):
 saved=torch.load(checkpoint,map_location='cpu',weights_only=True);model=QualityNet();model.load_state_dict(saved['state_dict']);return model.to(device).eval()
@torch.inference_mode()
def score_images(images,model,brisque,device):
 transform=v2.Compose([v2.ToImage(),v2.ToDtype(torch.float32,scale=True),v2.Normalize(mean=[.485,.456,.406],std=[.229,.224,.225])])
 rows=[]
 for frame,image in enumerate(images):
  for index,patch in enumerate(patches(image)):
   try:raw=brisque.score(patch)
   except (ValueError,cv2.error):raw=None
   prediction=torch.sigmoid(model(transform(patch).unsqueeze(0).to(device))).cpu().numpy()[0]
   rows.append({'frame':frame,'patch':index,'raw_brisque':raw,'learned_quality':float(prediction[0]*100)})
 valid=[r['raw_brisque'] for r in rows if r['raw_brisque'] is not None];learned=[r['learned_quality'] for r in rows]
 return {'brisque_mean':float(np.mean(valid)) if valid else None,'brisque_p80':float(np.percentile(valid,80)) if valid else None,'learned_quality_mean':float(np.mean(learned)),'learned_quality_p20':float(np.percentile(learned,20)),'valid_brisque_patches':len(valid),'patches':rows}
def video_frames(path,count):
 output=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(path)],capture_output=True,check=True,text=True,timeout=30)
 duration=float(json.loads(output.stdout)['format']['duration']);images=[]
 for position in np.linspace(.05,.95,count):
  data=subprocess.run(['ffmpeg','-v','error','-threads','1','-ss',str(duration*position),'-i',str(path),'-frames:v','1','-f','image2pipe','-vcodec','png','-threads','1','-'],capture_output=True,check=True,timeout=45).stdout
  with Image.open(io.BytesIO(data)) as image:images.append(image.convert('RGB').copy())
 return images
def main():
 p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('--kind',choices=['image','video'],default='image');p.add_argument('--checkpoint',type=Path,default=Path('quality/runs/pilot-v1/best.pt'));p.add_argument('--assets',type=Path,default=Path('quality/assets'));p.add_argument('--frames',type=int,default=8);p.add_argument('--output',type=Path);p.add_argument('--quality-db',type=Path);p.add_argument('--media-id');a=p.parse_args()
 if not 1<=a.frames<=16:raise ValueError('Use 1–16 sampled frames')
 device='mps' if torch.backends.mps.is_available() else 'cpu';torch.set_num_threads(3);cv2.setNumThreads(2);model=load_model(a.checkpoint,device);brisque=Brisque(a.assets)
 if a.kind=='image':
  with Image.open(a.input) as image:images=[ImageOps.exif_transpose(image).convert('RGB').copy()]
 else:images=video_frames(a.input,a.frames)
 result=score_images(images,model,brisque,device);result.update(kind=a.kind,frames=len(images),model_sha256=hashlib.sha256(a.checkpoint.read_bytes()).hexdigest(),parameters=model.parameter_count,score_directions={'brisque':'lower is better','learned_quality':'higher predicts better BRISQUE agreement'},assessment='spatial patch quality only; not human aesthetic or temporal video quality',production_validated=False)
 if a.output:a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2))
 if a.quality_db:
  if not a.media_id:raise ValueError('--media-id required for site-side scores')
  a.quality_db.parent.mkdir(parents=True,exist_ok=True);db=sqlite3.connect(a.quality_db);db.execute('create table if not exists quality_scores(media_id text,model_sha256 text,brisque real,learned_quality real,payload text,created real,primary key(media_id,model_sha256))')
  with db:db.execute('insert or replace into quality_scores values(?,?,?,?,?,?)',(a.media_id,result['model_sha256'],result['brisque_mean'],result['learned_quality_mean'],json.dumps(result),time.time()))
  db.close()
 print(json.dumps({k:v for k,v in result.items() if k!='patches'}))
if __name__=='__main__':main()
