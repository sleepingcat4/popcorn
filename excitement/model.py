"""Complete 98,177 parameter model; no external encoder at inference."""
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small,MobileNet_V3_Small_Weights

class ExcitementNet(nn.Module):
    def __init__(self,pretrained=False):
        super().__init__()
        # Retain only six early feature stages. All later stages are discarded.
        source=mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.DEFAULT if pretrained else None)
        self.features=nn.Sequential(*list(source.features.children())[:6],nn.AdaptiveAvgPool2d(1),nn.Flatten())
        self.head=nn.Sequential(nn.Linear(40,256),nn.ReLU(),nn.Dropout(.2),nn.Linear(256,24),nn.ReLU(),nn.Linear(24,1))
        self.parameter_count = sum(p.numel() for p in self.parameters())
        if self.parameter_count > 100_000:
            raise ValueError('Total parameter budget exceeded')

    def forward(self,x):
        return self.head(self.features(x)).squeeze(1)
