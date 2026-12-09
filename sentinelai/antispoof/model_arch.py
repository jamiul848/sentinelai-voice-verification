"""Custom Light CNN (LCNN) PyTorch architecture for anti-spoofing inference.

Reproduces the exact 122,882-parameter model defined in cells 9-11 of
SentinelAI_ECAPA_Training.ipynb (NOT the alternative LCNNBlock variant).

Class convention:
    - index 0: bona fide
    - index 1: spoof
"""

import torch
import torch.nn as nn


LCNN_EXPECTED_PARAMETER_COUNT = 122_882
LCNN_EXPECTED_INPUT_SHAPE = (1, 1, 60, 800)


class MFM(nn.Module):
    """Max-Feature-Map (2/1) element-wise competitive activation layer."""

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Split feature maps along channel dimension and take element-wise maximum."""
        x1, x2 = x.chunk(2, dim=1)
        return torch.maximum(x1, x2)


class LCNNSmall(nn.Module):
    """Lightweight Light CNN trained on 60x800 LFCC features (122,882 params)."""

    def __init__(self, num_classes: int = 2) -> None:
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 64, kernel_size=5, padding=2),
            MFM(),
            nn.MaxPool2d(2, 2),
            nn.Conv2d(32, 96, kernel_size=3, padding=1),
            MFM(),
            nn.MaxPool2d(2, 2),
            nn.Conv2d(48, 128, kernel_size=3, padding=1),
            MFM(),
            nn.MaxPool2d(2, 2),
            nn.Conv2d(64, 64, kernel_size=3, padding=1),
            MFM(),
            nn.AdaptiveAvgPool2d((1, 1)),
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(32, 32),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(32, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Run forward pass on input tensor of shape (batch, 1, 60, 800)."""
        x = self.features(x)
        return self.classifier(x)


def count_trainable_parameters(model: nn.Module) -> int:
    """Return total count of trainable parameters in a PyTorch module."""
    return sum(p.numel() for p in model.parameters() if p.requires_grad)
