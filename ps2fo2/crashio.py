"""crash.dat reader/writer (format as written by convert.write_crash):
   u32 nmodels; per model: 'NAME_crash\\0', u32 nsurf; per surface: u32 vcount, u32 rawbytes, raw vertex data (undamaged),
   vcount * 12 floats = [pos(3), crashpos(3), normal(3), normal(3)]."""
import struct
import numpy as np


def read(path):
    d = open(path, 'rb').read(); o = 0; n, = struct.unpack_from('<I', d, o); o += 4; out = []
    for _ in range(n):
        e = d.index(b'\0', o); name = d[o:e].decode(); o = e + 1
        ns, = struct.unpack_from('<I', d, o); o += 4; surfs = []
        for _ in range(ns):
            vc, rb = struct.unpack_from('<II', d, o); o += 8
            raw = d[o:o + rb]; o += rb
            rec = np.frombuffer(d, '<f4', vc * 12, o).reshape(vc, 12).copy(); o += vc * 48
            surfs.append(dict(raw=raw, rec=rec))
        out.append(dict(name=name[:-6] if name.endswith('_crash') else name, surfs=surfs))
    return out


def write(models, path):
    out = bytearray(struct.pack('<I', len(models)))
    for m in models:
        out += m['name'].encode() + b'_crash\0' + struct.pack('<I', len(m['surfs']))
        for s in m['surfs']:
            out += struct.pack('<II', len(s['rec']), len(s['raw'])) + s['raw'] + s['rec'].astype('<f4').tobytes()
    open(path, 'wb').write(bytes(out))
