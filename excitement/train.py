"""Train the tiny student on labeled images; an offline teacher never ships."""
import argparse,hashlib,json,os,random,time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.stats import rankdata
import torch
from torch import nn
from torch.utils.data import DataLoader,TensorDataset
from torchvision.models import mobilenet_v3_small,MobileNet_V3_Small_Weights
from .model import ExcitementNet

def metrics(scores,labels,threshold=.5):
    p=np.asarray(scores,dtype=float);y=np.asarray(labels,dtype=int)
    pos=int(y.sum());neg=len(y)-pos
    auc=float((rankdata(p)[y==1].sum()-pos*(pos+1)/2)/(pos*neg)) if pos and neg else None
    # Threshold-group AP handles tied scores without optimistic ordering.
    tp=fp=0;last_recall=0;ap=0
    for score in sorted(set(p),reverse=True):
        group=y[p==score];tp+=int(group.sum());fp+=len(group)-int(group.sum())
        recall=tp/pos if pos else 0;ap+=(recall-last_recall)*tp/(tp+fp);last_recall=recall
    predicted=p>=threshold;tp=int(np.sum(predicted&(y==1)));fp=int(np.sum(predicted&(y==0)))
    fn=pos-tp;tn=neg-fp
    return {'examples':len(y),'positives':pos,'prevalence':pos/len(y),'auroc':auc,'average_precision':float(ap),
        'threshold':float(threshold),'precision':tp/max(1,tp+fp),'recall':tp/max(1,pos),
        'balanced_accuracy':.5*(tp/max(1,pos)+tn/max(1,neg)),'true_positive':tp,'false_positive':fp,'false_negative':fn,'true_negative':tn}

def choose_threshold(p,y,min_precision=.65):
    p=np.asarray(p);y=np.asarray(y,dtype=bool);candidates=[]
    for threshold in np.linspace(.01,.999,990):
        selected=p>=threshold;tp=int(np.sum(selected&y));precision=tp/max(1,int(selected.sum()));recall=tp/max(1,int(y.sum()))
        if precision>=min_precision and recall>=.15:candidates.append((float(threshold),recall))
    if candidates:return max(candidates,key=lambda pair:pair[1])[0]
    return .95 # Abstain when validation cannot support useful precision.

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data',type=Path,default=Path('excitement/data/emoset-v1'))
    parser.add_argument('--run',type=Path,default=Path('excitement/runs/pilot-v1'));parser.add_argument('--epochs',type=int,default=50)
    parser.add_argument('--initialize',type=Path);parser.add_argument('--min-precision',type=float,default=.65)
    args=parser.parse_args();args.run.mkdir(parents=True,exist_ok=True)
    if args.epochs<1 or not .5<=args.min_precision<=1:raise ValueError('Positive epochs and validation precision between .5 and 1 are required')
    if (args.run/'best.pt').exists():raise RuntimeError('Preserving existing checkpoint; choose another run directory')
    torch.set_num_threads(3);torch.manual_seed(29);np.random.seed(29);random.seed(29)
    device='mps' if torch.backends.mps.is_available() else 'cpu'
    if device=='mps':torch.mps.set_per_process_memory_fraction(.45)
    rows=[json.loads(line) for line in (args.data/'manifest.jsonl').read_text().splitlines()]
    splits={s:[r for r in rows if r['split']==s] for s in ('train','val','test')}
    hashes={s:{r['sha256'] for r in rs} for s,rs in splits.items()}
    if any(hashes[a]&hashes[b] for a,b in [('train','val'),('train','test'),('val','test')]):raise ValueError('Data leakage')
    mean=torch.tensor([.485,.456,.406]).view(3,1,1);std=torch.tensor([.229,.224,.225]).view(3,1,1)
    data={}
    for split,rs in splits.items():
        images=[]
        for r in rs:
            with Image.open(args.data/r['image']) as im:images.append((torch.from_numpy(np.array(im.convert('RGB'),copy=True)).permute(2,0,1).float()/255-mean)/std)
        x=torch.stack(images);y=torch.tensor([r['label'] for r in rs],dtype=torch.float32)
        data[split]=(x,y)
    os.environ.setdefault('TORCH_HOME',str(Path('quality/assets/torch').resolve()))
    # ImageNet teacher is a training-only feature extractor. Student inference is self-contained.
    teacher=mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.DEFAULT).to(device).eval()
    teacher.classifier=nn.Identity();features={};started=time.time()
    with torch.inference_mode():
        for split,(x,y) in data.items():
            features[split]=torch.cat([teacher(batch.to(device)).cpu() for batch in x.split(32)])
    del teacher
    head=nn.Linear(576,1).to(device);optim=torch.optim.AdamW(head.parameters(),lr=.01,weight_decay=.03)
    best=-1;best_state=None
    for epoch in range(150):
        head.train()
        for f,y in DataLoader(TensorDataset(features['train'],data['train'][1]),batch_size=128,shuffle=True):
            optim.zero_grad();loss=nn.functional.binary_cross_entropy_with_logits(head(f.to(device)).squeeze(1),y.to(device));loss.backward();optim.step()
        if epoch%5==0:
            head.eval()
            with torch.no_grad():p=head(features['val'].to(device)).sigmoid().cpu().numpy().ravel()
            score=metrics(p,data['val'][1].numpy())['average_precision']
            if score>best:best=score;best_state={k:v.detach().cpu().clone() for k,v in head.state_dict().items()}
    head.load_state_dict(best_state);head.eval()
    with torch.no_grad():
        teacher_logits=head(features['train'].to(device)).cpu().squeeze(1).clamp(-5,5)
        teacher_test=head(features['test'].to(device)).sigmoid().cpu().numpy().ravel()
    print(json.dumps({'teacher_test':metrics(teacher_test,data['test'][1].numpy()),'teacher_training_only':True}),flush=True)
    del head,features
    model=ExcitementNet(pretrained=True).to(device)
    if args.initialize:model.load_state_dict(torch.load(args.initialize,map_location='cpu',weights_only=True)['state_dict'])
    optim=torch.optim.AdamW([{'params':model.features.parameters(),'lr':.0001 if args.initialize else .0002},{'params':model.head.parameters(),'lr':.0005 if args.initialize else .002}],weight_decay=.003)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(optim,args.epochs,eta_min=.00005)
    train=DataLoader(TensorDataset(*data['train'],teacher_logits),batch_size=32,shuffle=True)
    def predict(split):
        model.eval()
        with torch.no_grad():return torch.cat([model(x.to(device)).sigmoid().cpu() for x in data[split][0].split(32)]).numpy()
    best=-1;history=[]
    for epoch in range(args.epochs):
        model.train();total=0
        for parameter in model.features.parameters():parameter.requires_grad_(epoch>=2)
        if epoch<2:model.features.eval()
        for x,y,t in train:
            x=x.to(device);y=y.to(device);t=t.to(device)
            flip=torch.rand(len(x),device=device)<.5;x[flip]=x[flip].flip(-1)
            optim.zero_grad();logits=model(x)
            loss=.7*nn.functional.binary_cross_entropy_with_logits(logits,y)+.3*nn.functional.binary_cross_entropy_with_logits(logits,t.sigmoid())
            if not torch.isfinite(loss):raise RuntimeError('Non-finite training loss')
            loss.backward();nn.utils.clip_grad_norm_(model.parameters(),3);optim.step();total+=loss.item()*len(y)
        scheduler.step();p=predict('val');validation=metrics(p,data['val'][1].numpy())
        row={'epoch':epoch+1,'loss':total/len(data['train'][1]),'validation':validation,'seconds':round(time.time()-started)};history.append(row)
        if validation['average_precision']>best:
            best=validation['average_precision'];torch.save({'state_dict':{k:v.detach().cpu() for k,v in model.state_dict().items()},'epoch':epoch+1,'parameters':model.parameter_count},args.run/'best.pt')
        (args.run/'status.json').write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
    checkpoint=torch.load(args.run/'best.pt',map_location='cpu',weights_only=True);model.load_state_dict(checkpoint['state_dict'])
    validation=predict('val');threshold=choose_threshold(validation,data['val'][1].numpy(),args.min_precision);test=predict('test')
    test_metrics=metrics(test,data['test'][1].numpy(),threshold)
    passed=(test_metrics['auroc']>=.65 and test_metrics['average_precision']>=1.5*test_metrics['prevalence'] and test_metrics['precision']>=.6 and test_metrics['recall']>=.15)
    report={'state':'completed','parameters':model.parameter_count,'best_epoch':checkpoint['epoch'],'device':device,'seed':29,
        'split_sizes':{s:len(rs) for s,rs in splits.items()},'training':{'epochs':args.epochs,'batch_size':32,'optimizer':'AdamW','learning_rate_backbone':.0001 if args.initialize else .0002,'learning_rate_head':.0005 if args.initialize else .002,'head_warmup_epochs':2,'weight_decay':.003,'torch':str(torch.__version__),'loss':'0.7 supervised BCE + 0.3 training-only teacher soft BCE','minimum_validation_precision':args.min_precision,'initial_checkpoint_sha256':hashlib.sha256(args.initialize.read_bytes()).hexdigest() if args.initialize else None},'threshold_selected_on_validation':threshold,
        'validation':metrics(validation,data['val'][1].numpy(),threshold),'test':test_metrics,'teacher_test':metrics(teacher_test,data['test'][1].numpy()),
        'experimental_release_gate_passed':bool(passed),'seconds':time.time()-started,
        'checkpoint_sha256':hashlib.sha256((args.run/'best.pt').read_bytes()).hexdigest(),
        'manifest_sha256':hashlib.sha256((args.data/'manifest.jsonl').read_bytes()).hexdigest(),
        'definition':'General visual excitement: energetic, dramatic or stimulating content; EmoSet excitement is the training proxy.',
        'license':'Upstream EmoSet non-commercial research terms. Do not redistribute training images.',
        'limitations':['Benchmark image-emotion labels are an imperfect proxy for visual energy/drama.','No held-out human ratings on Threads/Yappy; domain transfer unverified.',
        'Score is a relative model index, not a calibrated probability or a person\'s emotional state.','Videos are sampled frames; no temporal action understanding.','Limited convenience sample, not the full benchmark.'],
        'teacher':'ImageNet MobileNetV3-small plus supervised binary head, training only; absent from deployed student.'}
    (args.run/'report.json').write_text(json.dumps(report,indent=2));(args.run/'history.json').write_text(json.dumps(history))
    np.savez_compressed(args.run/'heldout-predictions.npz',validation=validation,validation_labels=data['val'][1].numpy(),test=test,test_labels=data['test'][1].numpy())
    print(json.dumps(report),flush=True)

if __name__=='__main__':main()
