"""Local technical-quality distillation; validation/test groups never train the model."""
import argparse,collections,hashlib,json,math,os,random,subprocess,time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.stats import spearmanr
import torch
from torch import nn
from torch.utils.data import DataLoader,Dataset
from torchvision.transforms import v2
from .model import QualityNet,OUTPUTS

def atomic_json(path,data):
 temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,indent=2,allow_nan=False));temp.replace(path)
class Patches(Dataset):
 def __init__(self,root,split):
  self.root=Path(root);self.rows=[json.loads(line) for line in (self.root/'manifest.jsonl').read_text().splitlines() if line.strip()];self.rows=[r for r in self.rows if r['split']==split]
  self.transform=v2.Compose([v2.ToImage(),v2.ToDtype(torch.float32,scale=True),v2.Normalize(mean=[.485,.456,.406],std=[.229,.224,.225])])
 def __len__(self):return len(self.rows)
 def __getitem__(self,index):
  row=self.rows[index]
  with Image.open(self.root/row['patch']) as im:image=self.transform(im.convert('RGB'))
  return image,torch.tensor([row['target_quality'],*row['synthetic_labels']],dtype=torch.float32)
def metrics(pred,target):
 pred=np.asarray(pred);target=np.asarray(target);p=pred[:,0];t=target[:,0]
 correlation=float(spearmanr(p,t).statistic) if np.std(p)>1e-8 and np.std(t)>1e-8 else None
 if correlation is not None and not math.isfinite(correlation):correlation=None
 f1={}
 for i,name in enumerate(OUTPUTS[1:],1):
  positive=pred[:,i]>=.5;truth=target[:,i]>=.5;tp=np.sum(positive&truth);denominator=2*tp+np.sum(positive&~truth)+np.sum(~positive&truth)
  f1[name]=float(2*tp/denominator) if denominator else None
 return {'brisque_mae_points':float(np.mean(np.abs(p-t))*100),'brisque_spearman':correlation,'synthetic_f1':f1,'examples':len(target)}
@torch.inference_mode()
def evaluate(model,loader,device):
 model.eval();pred=[];target=[]
 for x,y in loader:
  pred.extend(torch.sigmoid(model(x.to(device))).cpu().numpy());target.extend(y.numpy())
 return metrics(pred,target),np.asarray(pred),np.asarray(target)
def main():
 p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=Path('quality/data/pilot-v1'));p.add_argument('--run',type=Path,default=Path('quality/runs/pilot-v1'));p.add_argument('--epochs',type=int,default=4);p.add_argument('--batch',type=int,default=16);p.add_argument('--seed',type=int,default=17);p.add_argument('--device',choices=['auto','mps','cpu'],default='auto');a=p.parse_args()
 if a.epochs<1 or a.batch<1:raise ValueError('Positive epochs/batch required')
 a.run.mkdir(parents=True,exist_ok=True)
 if (a.run/'best.pt').exists():raise RuntimeError('Existing trained artifacts are preserved; use a new run directory')
 torch.set_num_threads(3);random.seed(a.seed);np.random.seed(a.seed);torch.manual_seed(a.seed)
 device='mps' if a.device=='auto' and torch.backends.mps.is_available() else 'cpu' if a.device=='auto' else a.device
 if device=='mps':
  if not torch.backends.mps.is_available():raise RuntimeError('Requested MPS device unavailable')
  torch.mps.set_per_process_memory_fraction(.45)
 datasets={s:Patches(a.data,s) for s in ('train','val','test')}
 if min(len(x) for x in datasets.values())<12:raise RuntimeError('Insufficient group-held-out data')
 groups={s:{row['group'] for row in dataset.rows} for s,dataset in datasets.items()}
 if groups['train']&groups['val'] or groups['train']&groups['test'] or groups['val']&groups['test']:raise RuntimeError('Source-group leakage')
 generator=torch.Generator().manual_seed(a.seed)
 loaders={s:DataLoader(d,batch_size=a.batch,shuffle=s=='train',num_workers=0,generator=generator) for s,d in datasets.items()}
 os.environ.setdefault('TORCH_HOME',str(Path('quality/assets/torch').resolve()))
 model=QualityNet(pretrained=True).to(device)
 optimizer=torch.optim.AdamW([{'params':model.net.features.parameters(),'lr':1e-4},{'params':model.net.classifier.parameters(),'lr':5e-4}],weight_decay=1e-4,foreach=False)
 quality_loss=nn.SmoothL1Loss(beta=.1);aux_loss=nn.BCEWithLogitsLoss();started=time.time();best=float('inf');history=[]
 config={'total_parameters':model.parameter_count,'outputs':OUTPUTS,'device':device,'epochs':a.epochs,'batch':a.batch,'seed':a.seed,'groups':{s:len(g) for s,g in groups.items()},'examples':{s:len(d) for s,d in datasets.items()},'labels':'BRISQUE pseudo-labels plus controlled synthetic alterations; no human quality ratings','dataset_manifest_sha256':hashlib.sha256((a.data/'manifest.jsonl').read_bytes()).hexdigest(),'torch':str(torch.__version__)}
 atomic_json(a.run/'config.json',config)
 (a.run/'environment.txt').write_text(subprocess.run([os.sys.executable,'-m','pip','freeze'],capture_output=True,text=True,check=True).stdout)
 print(json.dumps({'started':config}),flush=True)
 initial,_,_=evaluate(model,loaders['val'],device);print(json.dumps({'initial_validation':initial}),flush=True)
 for epoch in range(a.epochs):
  model.freeze_backbone(epoch==0);model.train()
  if epoch==0:model.net.features.eval() # Preserve pretrained BN statistics during head warm-up.
  total=0;seen=0
  for step,(x,y) in enumerate(loaders['train'],1):
   x=x.to(device);y=y.to(device);optimizer.zero_grad(set_to_none=True);logits=model(x)
   loss=quality_loss(torch.sigmoid(logits[:,0]),y[:,0])+.1*aux_loss(logits[:,1:],y[:,1:])
   if not torch.isfinite(loss):raise RuntimeError('Non-finite training loss; preserving prior checkpoints')
   loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1);optimizer.step();total+=float(loss.detach().cpu())*len(x);seen+=len(x)
   if step%25==0:print(json.dumps({'epoch':epoch+1,'step':step,'steps':len(loaders['train']),'loss':total/seen,'seconds':round(time.time()-started)}),flush=True)
  validation,_,_=evaluate(model,loaders['val'],device);row={'epoch':epoch+1,'loss':total/seen,'validation':validation,'seconds':time.time()-started};history.append(row)
  if validation['brisque_mae_points']<best:
   best=validation['brisque_mae_points'];checkpoint={'state_dict':{k:v.detach().cpu() for k,v in model.state_dict().items()},'config':config,'epoch':epoch+1,'validation':validation};temp=a.run/'best.tmp';torch.save(checkpoint,temp);temp.replace(a.run/'best.pt')
  atomic_json(a.run/'status.json',{'state':'training','history':history,'best_validation_mae':best});print(json.dumps(row),flush=True)
 checkpoint=torch.load(a.run/'best.pt',map_location='cpu',weights_only=True);model.load_state_dict(checkpoint['state_dict']);model.to(device)
 test,pred,target=evaluate(model,loaders['test'],device)
 training_mean=float(np.mean([r['target_quality'] for r in datasets['train'].rows]));baseline=float(np.mean(np.abs(target[:,0]-training_mean))*100)
 np.savez_compressed(a.run/'heldout-predictions.npz',predictions=pred,targets=target)
 report={'state':'completed','config':config,'best_epoch':checkpoint['epoch'],'initial_validation':initial,'best_validation':checkpoint['validation'],'test':test,'constant_train_mean_test_mae_points':baseline,'beats_constant_baseline':test['brisque_mae_points']<baseline,'seconds':time.time()-started,'checkpoint_sha256':hashlib.sha256((a.run/'best.pt').read_bytes()).hexdigest(),'production_deployed':False,'limitations':['Validation and test measure agreement with BRISQUE, not human opinion.','Auxiliary outputs predict synthetic alterations; real-world defect calibration is not established.','Native 224px center patches do not assess whole-frame composition or temporal video quality.','Exact source files and their variants share a split; perceptually similar sources may remain.']}
 atomic_json(a.run/'report.json',report);atomic_json(a.run/'status.json',{'state':'completed','best_epoch':checkpoint['epoch'],'test':test});print(json.dumps(report),flush=True)
if __name__=='__main__':main()
