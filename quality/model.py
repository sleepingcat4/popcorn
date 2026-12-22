"""One shared, ImageNet-initialized backbone and five technical-quality outputs."""
import torch
import os,certifi
os.environ.setdefault('SSL_CERT_FILE',certifi.where())
from torch import nn
from torchvision.models import mobilenet_v3_small,MobileNet_V3_Small_Weights
OUTPUTS=['brisque_quality','synthetic_blur','synthetic_noise','synthetic_compression','synthetic_exposure']
class QualityNet(nn.Module):
 def __init__(self,pretrained=False):
  super().__init__()
  self.net=mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.DEFAULT if pretrained else None)
  channels=self.net.classifier[0].in_features
  self.net.classifier=nn.Sequential(nn.Dropout(.1),nn.Linear(channels,len(OUTPUTS)))
  self.parameter_count=sum(p.numel() for p in self.parameters())
  if self.parameter_count>=1000000:raise ValueError('Total model exceeds 1M parameter budget')
 def forward(self,x):return self.net(x)
 def freeze_backbone(self,freeze=True):
  for p in self.net.features.parameters():p.requires_grad=not freeze
