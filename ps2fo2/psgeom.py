"""NFS ProStreet GEOMETRY.BIN / TEXTURES.BIN reader (pure python + numpy)."""
import struct
import numpy as np
from eacomp import unwrap

BLOCK = 0x55441122


def _chunks(x, s, e):
    p = s
    while p + 8 <= e:
        cid, sz = struct.unpack_from('<II', x, p)
        yield cid, p + 8, sz
        p += 8 + sz


def _strip(x, o, sz):
    q = o
    while q < o + sz and struct.unpack_from('<I', x, q)[0] == 0x11111111:
        q += 4
    return q, o + sz


def read_blocks(d, off, csz):
    pos, rd, bl = off, 0, []
    while rd < csz:
        mg, _usz, tot = struct.unpack_from('<III', d, pos)
        if mg != BLOCK:
            raise ValueError('bad block magic at %x' % pos)
        bl.append(unwrap(d[pos + 24:pos + tot]))
        pos += tot; rd += tot
    return (bl[-1] + b''.join(bl[:-1])) if len(bl) > 1 else bl[0]


class Group:
    pass


class Part:
    pass


def parse_part(x, h):
    p = Part(); p.hash = h; p.groups = []; p.texhashes = []; p.raw = x
    ib = b''; vbs = []; gdata = b''
    for cid, o, sz in _chunks(x, 8, len(x)):
        q, e = _strip(x, o, sz)
        if cid == 0x134011:
            hd = x[q:e]
            p.bounds = struct.unpack_from('<8f', hd, 32)
            p.transform = struct.unpack_from('<16f', hd, 64)
            p.name = hd[0xb8:].split(b'\0')[0].decode()
        elif cid == 0x134012:
            b = x[q:e]; p.texhashes = [struct.unpack_from('<I', b, i * 8)[0] for i in range(len(b) // 8)]
        elif cid == 0x80134100:
            for c2, o2, s2 in _chunks(x, o, o + sz):
                q2, e2 = _strip(x, o2, s2)
                if c2 == 0x134b01: vbs.append(x[q2:e2])
                elif c2 == 0x134b02: gdata = x[q2:e2]
                elif c2 == 0x134b03: ib = x[q2:e2]
    idx_all = np.frombuffer(ib, '<u2')
    for i in range(len(gdata) // 128):
        g = Group(); r = gdata[i * 128:(i + 1) * 128]
        g.first = struct.unpack_from('<I', r, 0)[0]
        g.texslots = list(r[24:32])
        g.shader_flags = struct.unpack_from('<I', r, 40)[0]
        g.nidx = struct.unpack_from('<I', r, 44)[0]
        g.stride = r[82]
        g.matid = struct.unpack_from('<I', r, 36)[0]
        raw = vbs[i]
        n = len(raw) // g.stride
        a = np.frombuffer(raw[:n * 32], '<i2').reshape(n, 16)
        g.nverts = n
        g.pos = a[:, 0:3].astype(np.float32) / 3277.0
        g.uv = a[:, 4:6].astype(np.float32) / 32768.0
        g.color = np.frombuffer(raw[:n * 32], np.uint8).reshape(n, 32)[:, 12:16].copy()
        g.normal = a[:, 8:11].astype(np.float32) / 32767.0
        g.tangent = a[:, 12:15].astype(np.float32) / 32767.0
        g.idx = idx_all[g.first:g.first + g.nidx].reshape(-1, 3).astype(np.int32)
        p.groups.append(g)
    return p


def load_geometry(path):
    d = open(path, 'rb').read()
    tab = None
    for cid, o, sz in _chunks(d, 0x18, 0x10 + 8 + struct.unpack_from('<I', d, 0x14)[0]):
        if cid == 0x134004: tab = (o, sz)
    o, sz = tab; q, e = _strip(d, o, sz)
    parts = {}
    for i in range((e - q) // 24):
        h, off, cs, us, _a, _b = struct.unpack_from('<6I', d, q + i * 24)
        p = parse_part(read_blocks(d, off, cs), h)
        parts[p.name] = p
    return parts


def load_textures(path):
    d = open(path, 'rb').read()
    out = {}; ents = []
    def rec(a, b):
        for cid, o, sz in _chunks(d, a, b):
            if cid == 0x33310003: ents.append((o, sz))
            elif cid & 0x80000000: rec(o, o + sz)
    rec(0, len(d))
    o, s = ents[0]
    for i in range(s // 24):
        h, off, csz, ulen, _w, _z = struct.unpack_from('<6I', d, o + i * 24)
        data = read_blocks(d, off, csz)
        t = data[-148:]
        dsz = struct.unpack_from('<I', t, 28)[0]
        w, hh = struct.unpack_from('<HH', t, 40)
        out[h] = dict(hash=h, w=w, h=hh, data=data[:dsz], tail=t)
    return out


def find_marker(part, name_hash, nmax=64):
    """Position marker (UCGT 'MPoint'): record = hash, 3 x u32(0), 3 rows of (3 f32 + u32), position (4 f32). Returns (pos xyz, 3x3 rows) or None."""
    import struct as _s
    hb = _s.pack('<I', name_hash); x = part.raw; i = x.find(hb)
    while i >= 0:
        if i + 16 + 64 <= len(x):
            f = _s.unpack_from('<16f', x, i + 16)
            if abs(f[15] - 1.0) < 1e-3 and all(abs(v) < 100 for v in f):
                return (f[12], f[13], f[14]), [f[0:3], f[4:7], f[8:11]]
        i = x.find(hb, i + 1)
    return None
