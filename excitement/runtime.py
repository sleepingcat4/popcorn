"""Standalone ONNX inference, using complete frames and no pretrained encoder."""
import hashlib,json
from pathlib import Path
import numpy as np
from PIL import ImageOps
import onnxruntime as ort

def preprocess(image):
    image=ImageOps.pad(ImageOps.exif_transpose(image).convert('RGB'),(192,192),color=(124,116,104))
    x=np.asarray(image,dtype=np.float32)/255
    x=(x-np.array([.485,.456,.406],dtype=np.float32))/np.array([.229,.224,.225],dtype=np.float32)
    return np.ascontiguousarray(x.transpose(2,0,1))

class ExcitementRuntime:
    def __init__(self,root):
        root=Path(root);self.config=json.loads((root/'report.json').read_text())
        export=json.loads((root/'export.json').read_text())
        if hashlib.sha256((root/'model.onnx').read_bytes()).hexdigest()!=export['onnx_sha256']:raise ValueError('ONNX integrity mismatch')
        options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(root/'model.onnx'),sess_options=options,providers=['CPUExecutionProvider'])

    def score(self,frames):
        scores=[]
        for frame in frames:
            logits=self.session.run(None,{'images':preprocess(frame)[None]})[0]
            if not np.isfinite(logits).all():raise ValueError('Non-finite model output')
            scores.append(float(1/(1+np.exp(-np.clip(logits.reshape(-1)[0],-30,30)))))
        if not scores:raise ValueError('No valid frames')
        score=float(np.mean(scores))
        return {'score':score*100,'exciting':bool(score>=self.config['threshold_selected_on_validation']),
            'frames':len(scores),'frame_scores':[x*100 for x in scores],'experimental':True,
            'assessment':'apparent visual excitement from sampled full frames; no temporal or human-rating validation'}
