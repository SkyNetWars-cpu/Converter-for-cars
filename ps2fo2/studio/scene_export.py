"""BGM car folder (+ optional wheels BGM) -> JSON scene for the web viewer. FO2 coordinates (x right, y up, z forward)."""
import base64, os, sys, json
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from fobgm import BGM


def b64(a): return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()


def model_surfaces(b, mi):
    m = b.models[mi]; piv = np.array(b.meshes[mi].matrix[12:15], dtype=np.float32)
    out = []
    for si in m.surfaces:
        s = b.surfaces[si]; (vs, vo), (is_, io) = s.streams[:2]
        vb = b.streams[vs]; ib = b.streams[is_]; stride = vb.size
        raw = np.frombuffer(vb.data, np.uint8).reshape(-1, stride)[vo // stride: vo // stride + s.vcount]
        f = lambda a, n: np.frombuffer(raw[:, a:a + 4 * n].tobytes(), '<f4').reshape(-1, n)
        pos = f(0, 3) + piv
        nrm = f(12, 3) if stride >= 32 else None
        uv = f(24, 2) if stride == 32 else (f(stride - 8, 2) if stride >= 36 else None)
        idx = np.frombuffer(ib.data, '<u2')[io // 2: io // 2 + s.nindices].astype(np.int64) - vo // stride
        if s.polymode == 5:
            t = []
            for i in range(len(idx) - 2):
                a, c, d = idx[i], idx[i + 1], idx[i + 2]
                if len({a, c, d}) == 3: t.append((a, c, d) if i % 2 == 0 else (c, a, d))
            idx = np.array(t, dtype=np.int64).reshape(-1)
        out.append(dict(material=b.materials[s.material].name, pos=b64(pos.astype('<f4')), n=len(pos),
                        nrm=b64(nrm.astype('<f4')) if nrm is not None else None,
                        uv=b64(uv.astype('<f4')) if uv is not None else None, idx=b64(idx.astype('<u4'))))
    return out


def export(car_dir, wheels_bgm=None):
    b = BGM.load(os.path.join(car_dir, 'body.bgm'))
    sc = dict(models=[], objects={o.name1: [float(x) for x in o.matrix[12:15]] for o in b.objects},
              materials=[dict(name=m.name, tex=[t for t in m.tex if t], alpha=int(m.alpha), shader=int(m.shader)) for m in b.materials],
              textures=sorted(f for f in os.listdir(car_dir) if f.lower().endswith(('.tga', '.dds', '.png'))))
    for k, m in enumerate(b.models):
        sc['models'].append(dict(name=m.name, kind='body', surfaces=model_surfaces(b, k)))
    if wheels_bgm and os.path.exists(wheels_bgm):
        w = BGM.load(wheels_bgm)
        for k, m in enumerate(w.models):
            sc['models'].append(dict(name=m.name, kind='wheel', surfaces=model_surfaces(w, k)))
    rp = os.path.join(car_dir, 'conversion_report.json')
    if os.path.exists(rp): sc['frame'] = json.load(open(rp)).get('frame')
    return sc


if __name__ == '__main__':
    s = export(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(len(s['models']), 'models', sum(len(m['surfaces']) for m in s['models']), 'surfaces', s.get('frame'))
