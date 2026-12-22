import numpy as np
import torch
from .model import ExcitementNet
from .train import metrics,choose_threshold

def test_complete_model_budget_and_output():
    model=ExcitementNet().eval()
    assert sum(p.numel() for p in model.parameters())==98177
    with torch.inference_mode():result=model(torch.zeros(2,3,192,192))
    assert result.shape==(2,) and torch.isfinite(result).all()

def test_ranking_metrics_handle_ties():
    perfect=metrics([.1,.2,.8,.9],[0,0,1,1])
    assert perfect['auroc']==perfect['average_precision']==1
    tied=metrics([.5]*4,[0,0,1,1])
    assert tied['auroc']==tied['average_precision']==.5

def test_threshold_abstains_without_validation_support():
    assert choose_threshold(np.array([.5]*4),np.array([0,0,0,1]))==.95
