#!/usr/bin/env python3
"""Build a FlatOut 2 shared wheel file (tire_<MeshId>.bgm) from NFS wheel geometry.

Layout copied from a stock/hand-made FO2 file (tire_10.bgm):
  models  tire_fl_shadow, tire_fr_shadow, tire_rr_shadow, tire_rl_shadow   (position-only, material 'shadow', shader 13)
          tire_rr, tire_fr, tire_fl, tire_rl                               (flags 0x112, material 'tire', shader 7, alpha 1)
  one mesh per model, no dummies.
The whole wheel (tyre + rim + cap) is ONE surface per wheel; the texture is tire_<SkinId>.dds (256x128).

usage: python3 wheels.py --ps <NFS car dir> --out <dir> --mesh-id 20 --skin-id 17 [--kit 00 --lod A]
Rim/tyre UVs are packed into the left (tyre) and right (rim) half of the 256x128 atlas; the atlas itself
is NOT produced yet because the generic WHEEL / TIRE_STYLE textures are not in the car folder.
"""
import argparse, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from convert import PS, Builder, IDENT
from fobgm import Material

ORDER_SHADOW = ['fl', 'fr', 'rr', 'rl']          # same order as the reference file
ORDER_TIRE = ['rr', 'fr', 'fl', 'rl']


def collect(part):
    """-> dict(tyre=[groups], rim=[groups]) of ProStreet wheel part, by texture slot name."""
    return part.groups


def wheel_arrays(ps, part, side):
    """Convert one NFS wheel part to FO2 wheel-local arrays. side=+1 left wheel, -1 right wheel (mirrored)."""
    tv = np.concatenate([g.pos for g in part.groups if 'TIRE' in ' '.join(ps.slot_names(part, g))] or [g.pos for g in part.groups])
    yc = float((tv[:, 1].min() + tv[:, 1].max()) / 2)        # tyre centre plane (wheel axis = ProStreet Y)
    P, N, U, T = [], [], [], []
    off = 0
    for g in part.groups:
        is_tire = any('TIRE' in s for s in ps.slot_names(part, g))
        pos = g.pos.astype(np.float64); nrm = g.normal.astype(np.float64); uv = g.uv.astype(np.float64)
        ax = (pos[:, 1] - yc) * side                  # the rim FACE is the low-Y end of the NFS part: low Y -> outward (left: FO2 -X, right: +X)
        fp = np.stack([ax, pos[:, 2], pos[:, 0]], 1)
        fn = np.stack([nrm[:, 1] * side, nrm[:, 2], nrm[:, 0]], 1)
        u = uv.copy()
        u[:, 0] = (u[:, 0] % 1.0) * 0.5 + (0.0 if is_tire else 0.5)      # tyre -> left half, rim/cap -> right half
        idx = g.idx.astype(np.int64)
        if side < 0:                                  # the right wheel (x = -y) has det -1 -> reverse winding
            idx = idx[:, ::-1]
        P.append(fp); N.append(fn); U.append(u); T.append(idx + off); off += len(pos)
    return (np.concatenate(P).astype(np.float32), np.concatenate(N).astype(np.float32),
            np.concatenate(U).astype(np.float32), np.concatenate(T)), yc


def shadow_prism(r, w, n=12):
    """24-vertex prism (n-gon, axis X) used as the wheel shadow."""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = np.stack([np.zeros(n), r * np.sin(a), r * np.cos(a)], 1)
    pos = np.concatenate([ring + [-w / 2, 0, 0], ring + [w / 2, 0, 0]]).astype(np.float32)
    tris = []
    for i in range(n):
        j = (i + 1) % n
        tris += [(i, j, n + j), (i, n + j, n + i)]
    for i in range(1, n - 1):
        tris += [(0, i + 1, i), (n, n + i, n + i + 1)]
    return pos, np.array(tris, dtype=np.int64)


def build(ps, mesh_id, skin_id, front='WHEEL_TIRE_FRONT', rear='WHEEL_TIRE_REAR'):
    B = Builder()
    sh = Material(); sh.name = 'shadow'; sh.alpha = 0; sh.shader = 13
    ti = Material(); ti.name = 'tire'; ti.alpha = 1; ti.shader = 7; ti.tex = ['tire_%02d.TGA' % skin_id, '', '']
    B.material(sh); B.material(ti)
    fp, rp = ps.get(front), ps.get(rear) or ps.get(front)
    info = {}
    tire = {}
    for n in ORDER_TIRE:
        part = fp if n[0] == 'f' else rp
        side = 1 if n[1] == 'l' else -1
        arr, yc = wheel_arrays(ps, part, side)
        tire[n] = arr
        info[n] = dict(vertices=len(arr[0]), triangles=len(arr[3]))
    allv = np.concatenate([tire[n][0] for n in tire])
    r = float(max(abs(allv[:, 1]).max(), abs(allv[:, 2]).max())); w = float(allv[:, 0].max() - allv[:, 0].min())
    shadow = {}
    for n in ORDER_SHADOW:
        pos, tris = shadow_prism(r, w)
        s = B.add_surface('shadow', 0x2, pos, None, None, None, tris)
        shadow[n] = (s, pos)
    for n in ORDER_SHADOW:
        s, pos = shadow[n]
        B.add_model('tire_%s_shadow' % n, [s], np.zeros(3), False, (pos.min(0), pos.max(0)))
    for n in ORDER_TIRE:
        pos, nrm, uv, tris = tire[n]
        col = np.full((len(pos), 4), 255, dtype=np.uint8)
        s = B.add_surface('tire', 0x112, pos, nrm, uv, col, tris)
        B.add_model('tire_' + n, [s], np.zeros(3), False, (pos.min(0), pos.max(0)))
    bgm = B.finish([])
    return bgm, dict(mesh_id=mesh_id, skin_id=skin_id, radius=round(r, 4), width=round(w, 4), wheels=info,
                     db={'MeshId': mesh_id, 'SkinId': skin_id, 'FrontRadius': round(r, 4), 'RearRadius': round(r, 4),
                         'FrontWidth': round(w, 4), 'RearWidth': round(w, 4)})


def tire_atlas():
    """Placeholder 256x128 wheel texture in the stock layout: left half = tyre rubber, right half = rim metal.
    (the generic NFS WHEEL / TIRE_STYLE textures are not in the car folder, so real textures must be painted later)"""
    from PIL import Image
    yy, xx = np.mgrid[0:128, 0:256].astype(np.float32)
    left = xx < 128
    rub = 38 + 10 * np.sin(xx * 1.4) * (yy > 64)                       # faint tread pattern
    met = 170 + 25 * np.sin(yy * 0.35) + 0 * xx                        # brushed silver
    g = np.where(left, rub, met).clip(0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([g, g, np.minimum(g.astype(int) + 4, 255).astype(np.uint8), np.full_like(g, 255)]), 'RGBA')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ps', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--mesh-id', type=int, required=True); ap.add_argument('--skin-id', type=int, required=True)
    ap.add_argument('--kit', default='00'); ap.add_argument('--lod', default='A')
    a = ap.parse_args()
    ps = PS(a.ps, a.kit, a.lod)
    bgm, info = build(ps, a.mesh_id, a.skin_id)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, 'tire_%d.bgm' % a.mesh_id)
    open(path, 'wb').write(bgm.dump())
    json.dump(info, open(os.path.join(a.out, 'wheels_%d.json' % a.mesh_id), 'w'), indent=1)
    print('wrote', path, 'r=%.3f w=%.3f' % (info['radius'], info['width']))


if __name__ == '__main__':
    main()
