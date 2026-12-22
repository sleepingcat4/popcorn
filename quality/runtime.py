"""CPU-only inference for the deployed model; no PyTorch dependency."""
import hashlib,json,math
from pathlib import Path
import cv2,numpy as np,onnxruntime as ort
from PIL import Image,ImageOps
Image.MAX_IMAGE_PIXELS=20_000_000
class PopCornQuality:
 def __init__(self,root):
  root=Path(root);self.config=json.loads((root/'config.json').read_text());model=root/'model.onnx'
  if hashlib.sha256(model.read_bytes()).hexdigest()!=self.config['onnx_sha256']:raise ValueError('Model checksum mismatch')
  sources=json.loads((root/'sources.json').read_text())
  for name in ('brisque_model_live.yml','brisque_range_live.yml'):
   if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sources[name]['sha256']:raise ValueError('BRISQUE checksum mismatch')
  cv2.setNumThreads(1);options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1
  self.session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
  self.brisque=cv2.quality.QualityBRISQUE_create(str(root/'brisque_model_live.yml'),str(root/'brisque_range_live.yml'))
  self.mean=np.array([.485,.456,.406],dtype=np.float32);self.std=np.array([.229,.224,.225],dtype=np.float32)
 def patches(self,image):
  image=ImageOps.exif_transpose(image).convert('RGB');w,h=image.size
  if min(w,h)<224 or w*h>20_000_000:raise ValueError('Image dimensions outside scoring limits')
  seen=set();rows=[]
  for x,y in [(.5,.5),(.25,.25),(.75,.25),(.25,.75),(.75,.75)]:
   left=min(w-224,max(0,round(w*x)-112));top=min(h-224,max(0,round(h*y)-112))
   if (left,top) not in seen:seen.add((left,top));rows.append(np.asarray(image.crop((left,top,left+224,top+224)),dtype=np.uint8))
  return rows
 def score(self,images):
  predicted=[];raw=[];frames=0
  for image in images:
   patches=self.patches(image);pixels=np.stack([((patch.astype(np.float32)/255-self.mean)/self.std).transpose(2,0,1) for patch in patches])
   logits=self.session.run(None,{'pixels':pixels})[0];predicted.extend((100/(1+np.exp(-np.clip(logits[:,0],-40,40)))).tolist());frames+=1
   for patch in patches:
    try:
     value=float(self.brisque.compute(cv2.cvtColor(patch,cv2.COLOR_RGB2BGR))[0])
     if math.isfinite(value):raw.append(value)
    except cv2.error:pass
  if not predicted:raise ValueError('No valid patches')
  return {'score':float(np.mean(predicted)),'score_p20':float(np.percentile(predicted,20)),'brisque':float(np.mean(raw)) if raw else None,'frames':frames,'patches':len(predicted),'experimental':True,'assessment':'spatial quality only; not human aesthetics or temporal video quality'}
