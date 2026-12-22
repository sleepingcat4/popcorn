from pathlib import Path
import hashlib,random
import numpy as np
from PIL import Image
import torch
from quality.model import QualityNet
from quality.brisque import Brisque,group_split
from quality.prepare import distortions,native_patch
from quality.score import patches
from quality.train import metrics

def test_full_model_budget_and_forward():
 model=QualityNet();model.eval();assert model.parameter_count==929893
 with torch.inference_mode():result=model(torch.zeros(2,3,224,224))
 assert result.shape==(2,5) and torch.isfinite(result).all()
def test_group_split_is_stable_for_all_variants():
 group='a'*64
 assert {group_split(group) for _ in range(10)}=={group_split(group)}
 assert set(group_split(str(n)) for n in range(100))=={'train','val','test'}
def test_augmentations_preserve_original_and_dimensions():
 image=Image.fromarray(np.random.default_rng(42).integers(0,256,(300,400,3),dtype=np.uint8));original=hashlib.sha256(image.tobytes()).hexdigest();patch=native_patch(image)
 rows=list(distortions(patch,random.Random(42)))
 assert [r[0] for r in rows]==['original','blur','noise','compression','dark','bright']
 assert all(r[1].size==(224,224) and len(r[2])==4 for r in rows)
 assert hashlib.sha256(image.tobytes()).hexdigest()==original
def test_scoring_patches_remain_native_resolution():
 image=Image.new('RGB',(800,600));rows=patches(image)
 assert len(rows)==5 and all(row.size==(224,224) for row in rows)
 assert len(patches(Image.new('RGB',(224,224))))==1
def test_brisque_assets_and_real_computation():
 scorer=Brisque(Path('quality/assets'));image=Image.fromarray(np.random.default_rng(5).integers(0,256,(224,224,3),dtype=np.uint8))
 assert np.isfinite(scorer.score(image))
def test_heldout_metric_calculation():
 x=np.array([[.2,0,0,0,0],[.5,1,0,0,0],[.8,0,1,0,0]],dtype=np.float32)
 result=metrics(x,x);assert result['brisque_mae_points']==0 and abs(result['brisque_spearman']-1)<1e-6
