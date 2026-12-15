"""FlatOut 2 PDB database reader/writer (layout verified against gaycoderprincess/FlatOut2DBTool and a stock flatout2.db)."""
import struct

T_CHAR, T_STRING, T_BOOL, T_INT, T_FLOAT, T_RGBA, T_V2, T_V3, T_V4, T_NODE = 1, 2, 5, 6, 7, 8, 9, 10, 11, 12
ELEM = {1: 1, 2: 1, 5: 4, 6: 4, 7: 4, 8: 4, 9: 8, 10: 12, 11: 16, 12: 2}


class Value:
    def __init__(self, name, vtype, payload, arraytype=None, dataptr=0):
        self.name, self.type, self.payload, self.dataptr = name, vtype, bytes(payload), dataptr
        n = len(self.payload) // ELEM[vtype]
        self.arraytype = arraytype if arraytype is not None else (2 if vtype == T_STRING else (1 if n > 1 else 0))

    @property
    def count(self): return len(self.payload) // ELEM[self.type]

    def get(self):
        t, p = self.type, self.payload
        if t == T_STRING: return p.rstrip(b'\0').decode('latin1')
        fmt = {T_CHAR: 'B', T_BOOL: 'I', T_INT: 'i', T_FLOAT: 'f', T_RGBA: 'B', T_V2: 'f', T_V3: 'f', T_V4: 'f', T_NODE: 'h'}[t]
        n = len(p) // struct.calcsize(fmt)
        v = struct.unpack('<%d%s' % (n, fmt), p)
        if t in (T_V2, T_V3, T_V4):
            k = {T_V2: 2, T_V3: 3, T_V4: 4}[t]; v = [v[i:i + k] for i in range(0, n, k)]
            return list(v[0]) if len(v) == 1 and self.arraytype == 0 else [list(x) for x in v]
        if t == T_BOOL: v = tuple(bool(x) for x in v)
        return v[0] if (len(v) == 1 and self.arraytype == 0) else list(v)

    @staticmethod
    def make(name, vtype, value):
        if vtype == T_STRING:
            return Value(name, vtype, value.encode('latin1') + b'\0')
        fmt = {T_CHAR: 'B', T_BOOL: 'I', T_INT: 'i', T_FLOAT: 'f', T_RGBA: 'B', T_V2: 'f', T_V3: 'f', T_V4: 'f', T_NODE: 'h'}[vtype]
        flat = list(value) if isinstance(value, (list, tuple)) else [value]
        if flat and isinstance(flat[0], (list, tuple)): flat = [x for r in flat for x in r]
        if vtype == T_BOOL: flat = [int(bool(x)) for x in flat]
        return Value(name, vtype, struct.pack('<%d%s' % (len(flat), fmt), *flat))


class Node:
    def __init__(self, name, parent):
        self.name, self.parent, self.values = name, parent, []   # parent = node index or -1
        self.vtable = 0

    def find(self, name):
        for v in self.values:
            if v.name == name: return v


class PDB:
    def __init__(self):
        self.nodes = []; self.version = 512

    # ------------------------------------------------------------------ read
    @classmethod
    def load(cls, path):
        d = open(path, 'rb').read(); db = cls()
        ident, db.version, n = struct.unpack_from('<III', d, 0)
        assert ident == 0x1A424450, 'not a PDB file'
        for i in range(n):
            o = 12 + 20 * i
            vt, par, last, prev, cnt, pname, pvals = struct.unpack_from('<IhhhHII', d, o)
            name = d[o + pname:d.index(b'\0', o + pname)].decode('latin1')
            nd = Node(name, i + par if i else -1); nd.vtable = vt
            if cnt:
                p = o + pvals
                for _ in range(cnt):
                    pn, ty, size, at, dp = struct.unpack_from('<IBHBI', d, p)
                    nm = d[p + pn:d.index(b'\0', p + pn)].decode('latin1')
                    nd.values.append(Value(nm, ty, d[p + 12:p + 12 + size], at, dp)); p += 12 + size
            db.nodes.append(nd)
        return db

    # ------------------------------------------------------------------ paths
    def path(self, i):
        out = []
        while i >= 0: out.append(self.nodes[i].name); i = self.nodes[i].parent
        return '/'.join(reversed(out))

    def index(self, path):
        for i in range(len(self.nodes)):
            if self.path(i) == path: return i
        raise KeyError(path)

    def children(self, i): return [j for j, n in enumerate(self.nodes) if n.parent == i]

    # ------------------------------------------------------------------ write
    def dump(self):
        """Stock layout: header, node table, all value records back to back, 8-byte footer, deduplicated string pool."""
        nodes = self.nodes; n = len(nodes)
        out = bytearray(struct.pack('<III', 0x1A424450, self.version, n)) + bytearray(20 * n)
        lastchild = {}; prevsib = {}; seen = {}
        for i, nd in enumerate(nodes):
            if nd.parent >= 0:
                if nd.parent in lastchild: prevsib[i] = lastchild[nd.parent]
                lastchild[nd.parent] = i
        vrec = []                                   # (position, value)
        vals_pos = {}
        for i, nd in enumerate(nodes):
            vals_pos[i] = len(out)      # nodes without values point at the running position
            if nd.values:
                for v in nd.values:
                    vrec.append((len(out), v))
                    out += struct.pack('<IBHBI', 0, v.type, len(v.payload), v.arraytype, v.dataptr) + v.payload
        footer_pos = len(out); out += b'\0' * 8
        pool_start = len(out); out += b'null\0'; strpos = {'null': pool_start}; count = 1
        def intern(s):
            nonlocal count
            if s not in strpos:
                strpos[s] = len(out); out.extend(s.encode('latin1') + b'\0'); count += 1
            return strpos[s]
        npos = [intern(nd.name) for nd in nodes]
        for p, v in vrec: struct.pack_into('<I', out, p, intern(v.name) - p)
        struct.pack_into('<II', out, footer_pos, len(out) - pool_start, count)
        for i, nd in enumerate(nodes):
            base = 12 + 20 * i
            struct.pack_into('<IhhhHII', out, base, nd.vtable, (nd.parent - i) if i else 0,
                             (lastchild[i] - i) if i in lastchild else 0, (prevsib[i] - i) if i in prevsib else 0,
                             len(nd.values), npos[i] - base, (vals_pos[i] - base) if (nd.values or i) else 0)
        return bytes(out)
