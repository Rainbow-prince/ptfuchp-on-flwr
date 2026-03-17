from typing import Dict, Any

import torch
import torch.nn as nn


class VGGFeatureExtractor(nn.Module):
    """VGG-based CNN feature extractor for image preprocessing.

    This module extracts 4096-dimensional features from images using
    a pre-trained VGG-F network.

    Args:
        pretrain_model: Pre-trained model weights dictionary loaded from .mat file
    """

    def __init__(self, pretrain_model: Dict[str, Any] | None = None):
        super().__init__()
        self.features = nn.Sequential(
            # 0 conv1
            nn.Conv2d(in_channels=3, out_channels=64, kernel_size=11, stride=4),
            # 1 relu1
            nn.ReLU(inplace=True),
            # 2 norm1
            nn.LocalResponseNorm(size=2, k=2),
            # 3 pool1
            nn.ZeroPad2d((0, 1, 0, 1)),
            nn.MaxPool2d(kernel_size=(3, 3), stride=2),
            # 4 conv2
            nn.Conv2d(in_channels=64, out_channels=256, kernel_size=5, stride=1, padding=2),
            # 5 relu2
            nn.ReLU(inplace=True),
            # 6 norm2
            nn.LocalResponseNorm(size=2, k=2),
            # 7 pool2
            nn.MaxPool2d(kernel_size=(3, 3), stride=2),
            # 8 conv3
            nn.Conv2d(in_channels=256, out_channels=256, kernel_size=3, stride=1, padding=1),
            # 9 relu3
            nn.ReLU(inplace=True),
            # 10 conv4
            nn.Conv2d(in_channels=256, out_channels=256, kernel_size=3, stride=1, padding=1),
            # 11 relu4
            nn.ReLU(inplace=True),
            # 12 conv5
            nn.Conv2d(in_channels=256, out_channels=256, kernel_size=3, stride=1, padding=1),
            # 13 relu5
            nn.ReLU(inplace=True),
            # 14 pool5
            nn.MaxPool2d(kernel_size=(3, 3), stride=(2, 2), padding=(0, 0)),
            # 15 full_conv6
            nn.Conv2d(in_channels=256, out_channels=4096, kernel_size=6),
            # 16 relu6
            nn.ReLU(inplace=True),
            # 17 full_conv7
            nn.Conv2d(in_channels=4096, out_channels=4096, kernel_size=1),
            # 18 relu7
            nn.ReLU(inplace=True),
        )
        # fc8
        self.mean = torch.zeros(3, 224, 224)
        self._init(pretrain_model)

    def _init(self, data: Dict[str, Any] | None) -> None:
        """Initialize weights from pre-trained model.

        Args:
            data: Pre-trained model weights dictionary
        """
        if data is None:
            return
        weights = data["layers"][0]
        self.mean = torch.from_numpy(data["normalization"][0][0][0].transpose()).type(torch.float)
        for k, v in self.features.named_children():
            k = int(k)
            if isinstance(v, nn.Conv2d):
                if k > 1:
                    k -= 1
                v.weight.data = torch.from_numpy(weights[k][0][0][0][0][0].transpose())
                v.bias.data = torch.from_numpy(weights[k][0][0][0][0][1].reshape(-1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Extract features from input images.

        Args:
            x: Input images of shape (batch_size, 3, H, W)

        Returns:
            Extracted features of shape (batch_size, 4096)
        """
        x = x - self.mean.cuda()
        x = self.features(x)
        x = x.squeeze()
        return x


class ImageHashNet(nn.Module):
    """Image hashing network that transforms image features into hash codes.

    Args:
        y_dim: Dimension of input features (e.g., 4096 for VGG features)
        bit: Number of bits in the hash code
        norm: Whether to normalize the output hash codes
        mid_num1: Number of units in first hidden layer
        mid_num2: Number of units in subsequent hidden layers
        hidden_layer: Number of hidden layers
    """

    def __init__(
            self,
            y_dim: int,
            bit: int,
            norm: bool = True,
            mid_num1: int = 8192,
            mid_num2: int = 8192,
            hidden_layer: int = 3,
    ):
        super().__init__()
        self.module_name = "img_model"

        mid_num1 = mid_num1 if hidden_layer > 1 else bit
        modules = [nn.Linear(y_dim, mid_num1)]
        if hidden_layer >= 2:
            modules += [nn.ReLU(inplace=True)]
            pre_num = mid_num1
            for i in range(hidden_layer - 2):
                if i == 0:
                    modules += [nn.Linear(mid_num1, mid_num2), nn.ReLU(inplace=True)]
                else:
                    modules += [nn.Linear(mid_num2, mid_num2), nn.ReLU(inplace=True)]
                pre_num = mid_num2
            modules += [nn.Linear(pre_num, bit)]
        self.fc = nn.Sequential(*modules)
        self.norm = norm

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """Forward pass.

        Args:
            x: Input features of shape (batch_size, y_dim)

        Returns:
            Tuple of (pre_activation, hash_code):
                - pre_activation (hidden layer output for images projector/ hid_I_p): Output before tanh activation
                - hash_code: Normalized hash code (tanh(pre_activation) / norm)
        """
        out1 = self.fc(x)
        out = torch.tanh(out1)
        if self.norm:
            norm_x = torch.norm(out, dim=1, keepdim=True)
            out = out / norm_x
        return out1, out


class TextHashNet(nn.Module):
    """Text hashing network that transforms text features into hash codes.

    Args:
        y_dim: Dimension of input text features (e.g., 1386 for tag features)
        bit: Number of bits in the hash code
        norm: Whether to normalize the output hash codes
        mid_num1: Number of units in first hidden layer
        mid_num2: Number of units in subsequent hidden layers
        hidden_layer: Number of hidden layers
    """

    def __init__(
            self,
            y_dim: int,
            bit: int,
            norm: bool = True,
            mid_num1: int = 8192,
            mid_num2: int = 8192,
            hidden_layer: int = 2,
    ):
        super().__init__()
        self.module_name = "txt_model"

        mid_num1 = mid_num1 if hidden_layer > 1 else bit
        modules = [nn.Linear(y_dim, mid_num1)]
        if hidden_layer >= 2:
            modules += [nn.ReLU(inplace=True)]
            pre_num = mid_num1
            for i in range(hidden_layer - 2):
                if i == 0:
                    modules += [nn.Linear(mid_num1, mid_num2), nn.ReLU(inplace=True)]
                else:
                    modules += [nn.Linear(mid_num2, mid_num2), nn.ReLU(inplace=True)]
                pre_num = mid_num2
            modules += [nn.Linear(pre_num, bit)]
        self.fc = nn.Sequential(*modules)
        self.norm = norm

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """Forward pass.

        Args:
            x: Input features of shape (batch_size, y_dim)

        Returns:
            Tuple of (pre_activation, hash_code):
                - pre_activation: Output before tanh activation
                - hash_code: Normalized hash code (tanh(pre_activation) / norm)
        """
        out1 = self.fc(x)
        out = torch.tanh(out1)
        if self.norm:
            norm_x = torch.norm(out, dim=1, keepdim=True)
            out = out / norm_x
        return out1, out
