"""BRISQUE scores on native-resolution RGB patches; lower raw score is better."""
import hashlib,json,math
from pathlib import Path
import cv2
import numpy as np
class Brisque:
 def __init__(self,assets):
  root=Path(assets);manifest=json.loads((root/'sources.json').read_text())
  for name in ('brisque_model_live.yml','brisque_range_live.yml'):
   if hashlib.sha256((root/name).read_bytes()).hexdigest()!=manifest[name]['sha256']:raise ValueError('BRISQUE asset checksum mismatch')
  self.model=cv2.quality.QualityBRISQUE_create(str(root/'brisque_model_live.yml'),str(root/'brisque_range_live.yml'))
 def score(self,rgb):
  image=np.asarray(rgb,dtype=np.uint8)
  if image.ndim!=3 or image.shape[2]!=3 or min(image.shape[:2])<64:raise ValueError('BRISQUE requires a sufficiently large RGB image')
  score=float(self.model.compute(cv2.cvtColor(image,cv2.COLOR_RGB2BGR))[0])
  if not math.isfinite(score):raise ValueError('Non-finite BRISQUE score')
  return score
def group_split(content_hash,seed=17):
 bucket=int(hashlib.sha256((str(seed)+':'+content_hash).encode()).hexdigest()[:8],16)%10
 return 'test' if bucket==0 else 'val' if bucket==1 else 'train'
