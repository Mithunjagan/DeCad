"""Export Real-ESRGAN's compact general model (realesr-general-x4v3, BSD-3-Clause, Xintao Wang)
to ONNX for low-resolution schematic pages. Run with a Python that has torch; weights are not
committed:

  curl -L -o realesr-general-x4v3.pth https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth
  py -3.12 tools/export_sr_onnx.py realesr-general-x4v3.pth backend/.state/models/realesr-general-x4v3.onnx

Architecture: SRVGGNetCompact (64 features, 32 conv, PReLU, x4 pixel shuffle) as published in
Real-ESRGAN/basicsr; input/output RGB in [0, 1], NCHW, dynamic height/width.
"""
import sys

import torch
from torch import nn
from torch.nn import functional as F


class SRVGGNetCompact(nn.Module):
    def __init__(self, num_in_ch=3, num_out_ch=3, num_feat=64, num_conv=32, upscale=4):
        super().__init__()
        self.upscale = upscale
        self.body = nn.ModuleList([nn.Conv2d(num_in_ch, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)])
        for _ in range(num_conv):
            self.body.append(nn.Conv2d(num_feat, num_feat, 3, 1, 1))
            self.body.append(nn.PReLU(num_parameters=num_feat))
        self.body.append(nn.Conv2d(num_feat, num_out_ch * upscale * upscale, 3, 1, 1))
        self.upsampler = nn.PixelShuffle(upscale)

    def forward(self, x):
        out = x
        for layer in self.body:
            out = layer(out)
        return self.upsampler(out) + F.interpolate(x, scale_factor=self.upscale, mode='nearest')


def main(weights, output):
    state = torch.load(weights, map_location='cpu', weights_only=True)
    state = state.get('params_ema') or state.get('params') or state
    model = SRVGGNetCompact()
    model.load_state_dict(state, strict=True)
    model.eval()
    sample = torch.rand(1, 3, 64, 64)
    torch.onnx.export(model, sample, output, opset_version=17, input_names=['input'], output_names=['output'],
                      dynamic_axes={'input': {2: 'height', 3: 'width'}, 'output': {2: 'height', 3: 'width'}})
    print('exported', output)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
