"""Export the actual trained checkpoint and test CPU ONNX numerical parity."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np,onnx,onnxruntime as ort,torch
from .model import QualityNet,OUTPUTS
def main():
 p=argparse.ArgumentParser();p.add_argument('--checkpoint',type=Path,default=Path('quality/runs/pilot-v1/best.pt'));p.add_argument('--output',type=Path,default=Path('quality/runs/pilot-v1/release'));a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
 saved=torch.load(a.checkpoint,map_location='cpu',weights_only=True);model=QualityNet();model.load_state_dict(saved['state_dict']);model.eval();torch.set_num_threads(2)
 path=a.output/'model.onnx';dummy=torch.randn(1,3,224,224)
 torch.onnx.export(model,dummy,str(path),input_names=['pixels'],output_names=['logits'],dynamic_axes={'pixels':{0:'batch'},'logits':{0:'batch'}},opset_version=17,dynamo=False,external_data=False)
 onnx.checker.check_model(onnx.load(str(path)));options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1;session=ort.InferenceSession(str(path),sess_options=options,providers=['CPUExecutionProvider']);errors=[]
 for count in (1,5):
  x=np.random.default_rng(17+count).normal(size=(count,3,224,224)).astype(np.float32)
  with torch.inference_mode():expected=model(torch.from_numpy(x)).numpy()
  actual=session.run(None,{'pixels':x})[0];error=float(np.max(np.abs(actual-expected)));errors.append(error)
  if not np.allclose(actual,expected,rtol=1e-4,atol=1e-4):raise RuntimeError('ONNX parity check failed')
 manifest={'name':'PopCorn Quality','version':'pilot-v1','parameters':model.parameter_count,'checkpoint_sha256':hashlib.sha256(a.checkpoint.read_bytes()).hexdigest(),'onnx_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'outputs':OUTPUTS,'input':{'layout':'NCHW','size':[224,224],'native_resolution_patches':True,'rgb':True,'mean':[.485,.456,.406],'std':[.229,.224,.225]},'onnx_opset':17,'onnx_max_absolute_logit_error':max(errors),'experimental':True,'assessment':'spatial technical-quality estimate; not aesthetic or temporal validation'}
 (a.output/'config.json').write_text(json.dumps(manifest,indent=2));print(json.dumps(manifest),flush=True)
if __name__=='__main__':main()
