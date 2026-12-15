"""Tiny orthographic software renderer (painter's algorithm) for sanity checks."""
import numpy as np
from PIL import Image, ImageDraw

def render(meshes, view='side', size=(1400, 560), out='out.png', hl=None, up_axis=2, fwd_axis=0, lat_axis=1, scale=None):
    """meshes: list of (verts Nx3, tris Mx3, rgb). Orthographic view; axes given in the *source* coord system.
    side: horizontal=fwd_axis, vertical=up_axis; top: horizontal=fwd, vertical=lat; front: horizontal=lat, vertical=up."""
    if view == 'side': hx, vy, dz = fwd_axis, up_axis, lat_axis
    elif view == 'top': hx, vy, dz = fwd_axis, lat_axis, up_axis
    else: hx, vy, dz = lat_axis, up_axis, fwd_axis
    allv = np.concatenate([m[0] for m in meshes])
    lo = allv.min(0); hi = allv.max(0)
    w, h = size
    sc = scale or min((w - 40) / max(hi[hx] - lo[hx], 1e-6), (h - 40) / max(hi[vy] - lo[vy], 1e-6))
    img = Image.new('RGB', size, (240, 240, 240)); dr = ImageDraw.Draw(img)
    polys = []
    for v, t, c in meshes:
        p = v[t]                      # M,3,3
        a = p[:, 1] - p[:, 0]; b = p[:, 2] - p[:, 0]
        n = np.cross(a, b); ln = np.linalg.norm(n, axis=1, keepdims=True); n = n / np.maximum(ln, 1e-12)
        light = np.abs(n[:, dz]) * 0.6 + 0.4 if True else 1
        depth = p[:, :, dz].mean(1)
        sx = 20 + (p[:, :, hx] - lo[hx]) * sc
        sy = h - 20 - (p[:, :, vy] - lo[vy]) * sc
        for i in range(len(t)):
            polys.append((depth[i], sx[i], sy[i], light[i], c))
    polys.sort(key=lambda r: r[0])
    for d, sx, sy, l, c in polys:
        col = tuple(int(min(255, ch * l)) for ch in c)
        dr.polygon([(sx[0], sy[0]), (sx[1], sy[1]), (sx[2], sy[2])], fill=col)
    if hl:
        for (x, y, r, col) in hl:
            X = 20 + (x - lo[hx]) * sc; Y = h - 20 - (y - lo[vy]) * sc
            dr.ellipse([X - r * sc, Y - r * sc, X + r * sc, Y + r * sc], outline=col, width=2)
    img.save(out)
    return lo, hi, sc
