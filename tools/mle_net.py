"""MangaLineExtraction line network, run with OpenCV (no PyTorch needed).
Model: models/mle/mle_fp16.onnx — fp16 export of p1atdev/MangaLineExtraction-hf (MIT), itself from
ljsabc/MangaLineExtraction_PyTorch. See models/mle/NOTICE.txt and LICENSE.
Without the model file the converter still works: no line layer, or dark lines only (trace.py dark_lines)."""
import os

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(os.path.dirname(HERE), "models", "mle", "mle_fp16.onnx")


class NoModel(RuntimeError):
    pass


def load(path=None):
    path = path or MODEL
    if not os.path.isfile(path):
        raise NoModel("沒有線稿模型 models/mle/mle_fp16.onnx：執行 tools\\install-lines.ps1 下載，"
                      "或把抽線方式改成「只用暗細線」（不需要模型）")
    # read the bytes ourselves: OpenCV cannot open non-ASCII paths on Windows
    return cv2.dnn.readNetFromONNX(np.fromfile(path, np.uint8))


def extract(net, gray, max_side=1600):
    """gray: uint8 HxW image. Returns uint8 HxW, 255 = paper, dark = line."""
    h, w = gray.shape
    s = min(1.0, max_side / max(h, w))
    nh, nw = max(16, int(round(h * s / 16)) * 16), max(16, int(round(w * s / 16)) * 16)
    g = cv2.resize(gray, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    net.setInput(g.astype(np.float32)[None, None])
    o = np.clip(np.squeeze(net.forward()), 0, 255)
    return cv2.resize(o.astype(np.uint8), (w, h), interpolation=cv2.INTER_AREA)


FINE_SIDE = 3344  # long side of the fine line map; much beyond 2x of a ~1700 px picture the network stops seeing lines


def extract_fine(net, gray, tile=768, pad=64):
    """Lines of the picture enlarged up to 2x, run tile by tile. The result is larger than gray: trace it in its
    own coordinates and scale the paths down, so the strokes stay thin."""
    s = min(2.0, FINE_SIDE / max(gray.shape))
    g = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
    h, w = g.shape
    out = np.full((h, w), 255, np.uint8)
    for y in range(0, h, tile):
        for x in range(0, w, tile):
            x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(w, x + tile + pad), min(h, y + tile + pad)
            o = extract(net, g[y0:y1, x0:x1])
            bw, bh = min(tile, w - x), min(tile, h - y)
            out[y:y + bh, x:x + bw] = o[y - y0:y - y0 + bh, x - x0:x - x0 + bw]
    return out
