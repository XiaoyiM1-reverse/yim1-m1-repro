"""Pictures <-> the camera's 4:2:2 words (one little endian word = two pixels: bits 31..24 Cb, 23..16 Y left, 15..8 Cr, 7..0 Y right, full range), test photos."""
import io, os, sys
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
sys.path[:0] = [ROOT + 'tools']


def words(im):
    """PIL picture -> array of <u4, h x w/2"""
    a = np.asarray(im.convert('YCbCr')).astype(np.uint32); h, w = a.shape[:2]
    c = (a[:, 0::2, 1:] + a[:, 1::2, 1:] + 1) // 2
    return (c[..., 0] << 24 | a[:, 0::2, 0] << 16 | c[..., 1] << 8 | a[:, 1::2, 0]).astype('<u4')


def planes(b, w, h):
    """bytes or array of words -> Y (h x w), Cb, Cr (h x w/2)"""
    a = np.frombuffer(b, '<u4', w * h // 2).reshape(h, w // 2) if not isinstance(b, np.ndarray) else b
    y = np.empty((h, w), np.uint8); y[:, 0::2] = a >> 16 & 255; y[:, 1::2] = a & 255
    return y, (a >> 24).astype(np.uint8), (a >> 8 & 255).astype(np.uint8)


def picture(b, w, h):
    y, cb, cr = planes(b, w, h); f = lambda c: np.repeat(c, 2, 1)
    return Image.fromarray(np.dstack([y, f(cb), f(cr)]), 'YCbCr')


_cache = {}
def photo(k, w, h, turn=1, noise=3):
    """one of the photographs that are part of the camera's own program (640x480), enlarged to w x h, with a little grain; turn = EXIF orientation: the scene is
    stored so that a viewer who obeys that value sees it upright"""
    if h <= 1080: noise = 0.7                                       # a scaled down picture has less grain
    key = (k, w, h, turn)
    if key not in _cache:
        import mock_camera
        im = Image.open(io.BytesIO(mock_camera.TEMPLATES[k])).convert('RGB')
        if turn in (6, 8): im = im.crop((140, 0, 500, 480))
        im = {1: im, 3: im.transpose(Image.ROTATE_180), 6: im.transpose(Image.ROTATE_90), 8: im.transpose(Image.ROTATE_270)}[turn]
        a, b = im.size; r = w / h
        if a / b > r: q = round(b * r); im = im.crop(((a - q) // 2, 0, (a - q) // 2 + q, b))
        else: q = round(a / r); im = im.crop((0, (b - q) // 2, a, (b - q) // 2 + q))
        a = np.asarray(im.resize((w, h), Image.BICUBIC)).astype(np.int16)
        a += np.random.default_rng(k * 100 + turn).normal(0, noise, (h, w, 1)).astype(np.int16)
        _cache[key] = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return _cache[key]


def upright(im, turn):
    return {1: im, 3: im.transpose(Image.ROTATE_180), 6: im.transpose(Image.ROTATE_270), 8: im.transpose(Image.ROTATE_90)}[turn]
