"""FlatOut 2 .bgm (car model) reader / writer.  Layout verified against
gaycoderprincess/FlatOutW32BGMTool (w32parser.h / w32writer.h)."""
import struct

class Reader:
    def __init__(self, d): self.d = d; self.p = 0
    def u32(self):
        v = struct.unpack_from('<I', self.d, self.p)[0]; self.p += 4; return v
    def i32(self):
        v = struct.unpack_from('<i', self.d, self.p)[0]; self.p += 4; return v
    def f32s(self, n):
        v = struct.unpack_from('<%df' % n, self.d, self.p); self.p += 4 * n; return list(v)
    def i32s(self, n):
        v = struct.unpack_from('<%di' % n, self.d, self.p); self.p += 4 * n; return list(v)
    def cstr(self):
        e = self.d.index(b'\0', self.p); s = self.d[self.p:e].decode('latin1'); self.p = e + 1; return s
    def raw(self, n):
        v = self.d[self.p:self.p + n]; self.p += n; return bytes(v)


class Material:
    def __init__(self):
        self.name = ''; self.alpha = 0; self.v92 = 0; self.num_tex = 1; self.shader = 0
        self.use_colormap = 0; self.v74 = 0
        self.v108 = [0, 0, 0]; self.v109 = [0, 0, 0]
        self.v98 = [0] * 4; self.v99 = [0] * 4; self.v100 = [0] * 4; self.v101 = [0] * 4
        self.v102 = 0; self.tex = ['', '', '']

class VBuf:
    kind = 1
    def __init__(self): self.extra = 0; self.count = 0; self.size = 0; self.flags = 0; self.data = b''
class IBuf:
    kind = 2
    def __init__(self): self.extra = 0; self.count = 0; self.data = b''

class Surface:
    def __init__(self):
        self.veg = 0; self.material = 0; self.vcount = 0; self.flags = 0
        self.polycount = 0; self.polymode = 5; self.nindices = 0
        self.streams = []     # [(stream_id, offset)]

class Model:
    def __init__(self):
        self.unk = 0; self.name = ''; self.center = [0, 0, 0]; self.radius = [0, 0, 0]
        self.fradius = 0.0; self.surfaces = []

class Mesh:
    def __init__(self):
        self.name1 = ''; self.name2 = ''; self.flags = 0; self.group = -1
        self.matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]; self.models = []

class Obj:
    def __init__(self):
        self.name1 = ''; self.name2 = ''; self.flags = 0
        self.matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


class BGM:
    def __init__(self):
        self.version = 0x20000
        self.materials = []; self.streams = []; self.surfaces = []
        self.models = []; self.meshes = []; self.objects = []

    @staticmethod
    def load(path):
        d = open(path, 'rb').read(); r = Reader(d); b = BGM()
        b.version = r.u32()
        for _ in range(r.u32()):
            assert r.u32() == 0x4354414D
            m = Material(); m.name = r.cstr()
            m.alpha = r.i32(); m.v92 = r.i32(); m.num_tex = r.i32(); m.shader = r.i32()
            m.use_colormap = r.i32(); m.v74 = r.i32()
            m.v108 = r.i32s(3); m.v109 = r.i32s(3)
            m.v98 = r.i32s(4); m.v99 = r.i32s(4); m.v100 = r.i32s(4); m.v101 = r.i32s(4)
            m.v102 = r.i32(); m.tex = [r.cstr(), r.cstr(), r.cstr()]
            b.materials.append(m)
        for _ in range(r.u32()):
            t = r.u32()
            if t == 1:
                v = VBuf(); v.extra = r.u32(); v.count = r.u32(); v.size = r.u32(); v.flags = r.u32()
                v.data = r.raw(v.count * v.size); b.streams.append(v)
            elif t == 2:
                v = IBuf(); v.extra = r.u32(); v.count = r.u32(); v.data = r.raw(v.count * 2); b.streams.append(v)
            else:
                raise ValueError('stream type %d' % t)
        for _ in range(r.u32()):
            s = Surface(); s.veg = r.i32(); s.material = r.i32(); s.vcount = r.i32(); s.flags = r.i32()
            s.polycount = r.i32(); s.polymode = r.i32(); s.nindices = r.i32()
            n = r.i32(); s.streams = [(r.u32(), r.u32()) for _ in range(n)]
            b.surfaces.append(s)
        for _ in range(r.u32()):
            assert r.u32() == 0x444F4D42
            m = Model(); m.unk = r.i32(); m.name = r.cstr()
            m.center = r.f32s(3); m.radius = r.f32s(3); m.fradius = r.f32s(1)[0]
            m.surfaces = r.i32s(r.u32()); b.models.append(m)
        for _ in range(r.u32()):
            assert r.u32() == 0x4853454D
            m = Mesh(); m.name1 = r.cstr(); m.name2 = r.cstr(); m.flags = r.u32(); m.group = r.i32()
            m.matrix = r.f32s(16); m.models = r.i32s(r.u32()); b.meshes.append(m)
        for _ in range(r.u32()):
            assert r.u32() == 0x434A424F
            o = Obj(); o.name1 = r.cstr(); o.name2 = r.cstr(); o.flags = r.u32(); o.matrix = r.f32s(16)
            b.objects.append(o)
        b.trailing = d[r.p:]
        return b

    def dump(self):
        w = bytearray()
        def cs(s): w.extend(s.encode('latin1') + b'\0')
        w += struct.pack('<II', self.version, len(self.materials))
        for m in self.materials:
            w += struct.pack('<I', 0x4354414D); cs(m.name)
            w += struct.pack('<6i', m.alpha, m.v92, m.num_tex, m.shader, m.use_colormap, m.v74)
            w += struct.pack('<3i3i4i4i4i4ii', *m.v108, *m.v109, *m.v98, *m.v99, *m.v100, *m.v101, m.v102)
            for t in m.tex: cs(t)
        w += struct.pack('<I', len(self.streams))
        for s in self.streams:
            if s.kind == 1:
                w += struct.pack('<5I', 1, s.extra, s.count, s.size, s.flags) + s.data
            else:
                w += struct.pack('<4I', 2, s.extra, s.count) [:16] if False else struct.pack('<3I', 2, s.extra, s.count) + s.data
        w += struct.pack('<I', len(self.surfaces))
        for s in self.surfaces:
            w += struct.pack('<8i', s.veg, s.material, s.vcount, s.flags, s.polycount, s.polymode, s.nindices, len(s.streams))
            for a, o in s.streams: w += struct.pack('<II', a, o)
        w += struct.pack('<I', len(self.models))
        for m in self.models:
            w += struct.pack('<Ii', 0x444F4D42, m.unk); cs(m.name)
            w += struct.pack('<3f3ff', *m.center, *m.radius, m.fradius)
            w += struct.pack('<I', len(m.surfaces)) + struct.pack('<%di' % len(m.surfaces), *m.surfaces)
        w += struct.pack('<I', len(self.meshes))
        for m in self.meshes:
            w += struct.pack('<I', 0x4853454D); cs(m.name1); cs(m.name2)
            w += struct.pack('<Ii16f', m.flags, m.group, *m.matrix)
            w += struct.pack('<I', len(m.models)) + struct.pack('<%di' % len(m.models), *m.models)
        w += struct.pack('<I', len(self.objects))
        for o in self.objects:
            w += struct.pack('<I', 0x434A424F); cs(o.name1); cs(o.name2)
            w += struct.pack('<I16f', o.flags, *o.matrix)
        return bytes(w) + getattr(self, 'trailing', b'')
