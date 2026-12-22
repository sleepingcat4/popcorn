import argparse,hashlib,json
from pathlib import Path
import numpy as np
import torch
import onnxruntime as ort
import onnx
from .model import ExcitementNet

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,default=Path('excitement/runs/pilot-v1'));a=p.parse_args()
    checkpoint=torch.load(a.run/'best.pt',map_location='cpu',weights_only=True)
    model=ExcitementNet().eval();model.load_state_dict(checkpoint['state_dict'])
    x=torch.randn(1,3,192,192)
    torch.onnx.export(model,x,str(a.run/'model.onnx'),input_names=['images'],output_names=['logits'],opset_version=17,dynamo=False,external_data=False)
    onnx.checker.check_model(onnx.load(str(a.run/'model.onnx')))
    session=ort.InferenceSession(str(a.run/'model.onnx'),providers=['CPUExecutionProvider'])
    with torch.inference_mode():expected=model(x).numpy()
    actual=session.run(None,{'images':x.numpy()})[0];error=float(np.max(np.abs(actual-expected)))
    if error>1e-4:raise RuntimeError('ONNX parity check failed')
    (a.run/'export.json').write_text(json.dumps({'parameters':model.parameter_count,'max_logit_error':error,'input':[1,3,192,192],
        'onnx_sha256':hashlib.sha256((a.run/'model.onnx').read_bytes()).hexdigest()},indent=2))
    print(json.dumps({'parameters':model.parameter_count,'max_logit_error':error}),flush=True)

if __name__=='__main__':main()
