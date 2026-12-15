"""Texture helpers: DXT decode (via Pillow), TGA writer, DXT3 DDS writer with mipmaps."""
import struct
import numpy as np
from PIL import Image


def decode_ps_texture(t):
    """ProStreet texture dict -> PIL RGBA image. Format deduced from data size (DXT1 = 0.5 B/px)."""
    w, h, n = t['w'], t['h'], len(t['data'])
    fmt = 1 if n == w * h // 2 else 3          # DXT1 or DXT3/5 (both 1 B/px); name tag decides 3 vs 5
    tail = t['tail']
    if b'DXT5' in tail[-16:]: fmt = 3
    img = Image.frombytes('RGBA', (w, h), t['data'], 'bcn', fmt)
    return img


def write_tga(img, path):
    """32-bit uncompressed TGA, top-left origin, 8 alpha bits (same header as FO2 stock textures)."""
    img = img.convert('RGBA'); w, h = img.size
    hdr = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, w, h, 32, 0x28)
    bgra = np.asarray(img)[:, :, [2, 1, 0, 3]].tobytes()
    open(path, 'wb').write(hdr + bgra)


def _rgb565(c):
    c = c.astype(np.int32)
    return ((c[..., 0] >> 3) << 11) | ((c[..., 1] >> 2) << 5) | (c[..., 2] >> 3)


def dxt3_encode(rgba):
    """rgba: HxWx4 uint8 (H,W multiple of 4). Simple range-fit DXT3 encoder (vectorised)."""
    h, w = rgba.shape[:2]
    b = rgba.reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
    rgb = b[:, :, :3].astype(np.float32)
    lo = rgb.min(1); hi = rgb.max(1)
    c0 = _rgb565(hi.astype(np.uint8)); c1 = _rgb565(lo.astype(np.uint8))
    swap = c0 < c1                                   # DXT3 needs no ordering, but keep c0>c1 anyway
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    def dec(c):
        r = (c >> 11) & 31; g = (c >> 5) & 63; bb = c & 31
        return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (bb << 3) | (bb >> 2)], -1).astype(np.float32)
    p0, p1 = dec(c0), dec(c1)
    pal = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], 1)        # N,4,3
    d = ((rgb[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)              # N,16,4
    idx = d.argmin(-1).astype(np.uint32)
    bits = (idx << (2 * np.arange(16, dtype=np.uint32))).sum(1).astype(np.uint32)
    a = (b[:, :, 3] >> 4).astype(np.uint64)
    abits = (a << (4 * np.arange(16, dtype=np.uint64))).sum(1)
    n = len(b); out = np.zeros(n, dtype=[('a', '<u8'), ('c0', '<u2'), ('c1', '<u2'), ('i', '<u4')])
    out['a'] = abits; out['c0'] = c0; out['c1'] = c1; out['i'] = bits
    return out.tobytes()


def write_dds_dxt3(img, path, mips=True):
    img = img.convert('RGBA'); w, h = img.size
    levels = []; cur = img
    while True:
        levels.append(dxt3_encode(np.asarray(cur)) if cur.size[0] >= 4 and cur.size[1] >= 4
                      else dxt3_encode(np.asarray(cur.resize((4, 4)))))
        if not mips or (cur.size[0] == 1 and cur.size[1] == 1): break
        cur = cur.resize((max(1, cur.size[0] // 2), max(1, cur.size[1] // 2)), Image.BOX)
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000 | (0x20000 if len(levels) > 1 else 0)
    hdr = struct.pack('<4s7I44x', b'DDS ', 124, flags, h, w, len(levels[0]), 0, len(levels))
    pf = struct.pack('<2I4s5I', 24, 4, b'DXT3', 0, 0, 0, 0, 0)
    caps = struct.pack('<4I4x', 0x1000 | (0x400008 if len(levels) > 1 else 0), 0, 0, 0)
    open(path, 'wb').write(hdr + pf + caps + b''.join(levels))
