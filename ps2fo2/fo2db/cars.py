"""Add cars to a FlatOut 2 PDB database by cloning an existing car's nodes (Body/Engine/Gearbox/Suspension/Tires + car node)."""
import copy, struct
from fo2db.fopdb import PDB, Node, Value, T_NODE, T_STRING, T_INT, T_FLOAT

CLASS_PREFIX = {'Beginner': 'Derby', 'Amateur': 'Race', 'Professional': 'Street', 'Bonus': 'Bonus', 'Stunt': 'Stunt'}
PART_KINDS = ('Body', 'Engine', 'Gearbox', 'Suspension', 'Tires')


def subtree_end(db, i):
    """Index after the last descendant of node i (the tree is stored depth-first)."""
    j = i + 1
    anc = {i}
    while j < len(db.nodes) and db.nodes[j].parent in anc:
        anc.add(j); j += 1
    return j


def check_dfs(db):
    for i, n in enumerate(db.nodes):
        if n.parent >= 0:
            assert n.parent < i, 'parent after child at %d' % i
    # every subtree contiguous
    for i in range(len(db.nodes)):
        end = subtree_end(db, i)
        for j in range(end, len(db.nodes)):
            p = db.nodes[j].parent
            while p >= 0:
                assert p != i, 'subtree of %d not contiguous (node %d)' % (i, j)
                p = db.nodes[p].parent


def insert_node(db, pos, node):
    """Insert node at index pos (node.parent given as the final index of its parent, which must be < pos). Fixes all references."""
    assert node.parent < pos
    for n in db.nodes + [node]:
        if n is not node and n.parent >= pos: n.parent += 1
        for v in n.values:
            if v.type == T_NODE:
                a = list(struct.unpack('<%dh' % (len(v.payload) // 2), v.payload))
                v.payload = struct.pack('<%dh' % len(a), *[x + 1 if x >= pos else x for x in a])
    db.nodes.insert(pos, node)


def set_value(node, name, vtype, value):
    v = Value.make(name, vtype, value)
    old = node.find(name)
    if old is None: node.values.append(v)
    else: old.type, old.payload, old.arraytype = v.type, v.payload, v.arraytype


def add_child(db, parent_idx, name, values):
    pos = subtree_end(db, parent_idx)
    n = Node(name, parent_idx); n.values = values
    insert_node(db, pos, n)
    return pos


def clone_values(node): return [Value(v.name, v.type, v.payload, v.arraytype, v.dataptr) for v in node.values]


def next_free(db, parent_path, prefix, start=1):
    names = {db.nodes[c].name for c in db.children(db.index(parent_path))}
    n = start
    while True:
        nm = '%s%02d' % (prefix, n)
        if nm not in names: return n, nm
        n += 1


def _apply(node, ov, label):
    for k, v in (ov or {}).items():
        old = node.find(k); assert old is not None, 'no %s.%s' % (label, k)
        nv = Value.make(k, old.type, v); old.payload, old.arraytype = nv.payload, nv.arraytype


def add_car(db, template_path, cls, name, data_path, price=None, mass=None, overrides=None, tires=None, car_number=None):
    """template_path e.g. 'root/Data/Cars/Amateur/Car01'. overrides = {'Engine': {'PeakPower': [lo, hi]}, 'Body': {...}, 'Gearbox': ..., 'Suspension': ..., 'Car': {...}}.
    Clones the car node and its Body/Engine/Gearbox/Suspension/Tires nodes, registers the car in FlatOut2/Cars. Returns info dict."""
    overrides = overrides or {}
    used = []
    for c in db.children(db.index('root/Data/Cars')):
        for k in db.children(c):
            nm = db.nodes[k].name
            if nm.startswith('Car') and nm[3:].isdigit(): used.append(int(nm[3:]))
    num = car_number or (max(used) + 1)
    car_node_name = 'Car%02d' % num
    prefix = CLASS_PREFIX[cls]
    pname = '%sCar%02d' % (prefix, num)
    tpl = db.index(template_path)
    part_src = {kind: db.nodes[db.nodes[tpl].find(kind).get()].name for kind in PART_KINDS}
    part_src_path = {kind: db.path(db.nodes[tpl].find(kind).get()) for kind in PART_KINDS}
    # 1) car node first (its references are valid at this moment and are kept in sync by insert_node)
    cn = Node(car_node_name, 0); cn.values = clone_values(db.nodes[tpl])
    cp = db.index('root/Data/Cars/' + cls); cn.parent = cp
    insert_node(db, subtree_end(db, cp), cn)
    # 2) part nodes (cloned at insertion time from their current position)
    for kind in PART_KINDS:
        src = db.index(part_src_path[kind])
        n = Node(pname, 0); n.values = clone_values(db.nodes[src])
        _apply(n, overrides.get(kind), kind)
        if kind == 'Tires' and tires: _apply(n, tires, 'Tires')
        pi = db.index('root/Data/Parts/' + kind); n.parent = pi
        insert_node(db, subtree_end(db, pi), n)
    # 3) point the car at its new parts and set its own fields
    ci = db.index('root/Data/Cars/%s/%s' % (cls, car_node_name)); cn = db.nodes[ci]
    for kind in PART_KINDS:
        old = cn.find(kind); old.payload = Value.make(kind, T_NODE, db.index('root/Data/Parts/%s/%s' % (kind, pname))).payload
    set_value(cn, 'Name', T_STRING, name); set_value(cn, 'DataPath', T_STRING, data_path)
    if price is not None: set_value(cn, 'Price', T_INT, int(price))
    if mass is not None: set_value(cn, 'Mass', 9, mass)
    _apply(cn, overrides.get('Car'), 'Car')
    # 4) register in FlatOut2/Cars
    reg = db.nodes[db.index('root/FlatOut2/Cars')].find('Car')
    a = list(struct.unpack('<%dh' % reg.count, reg.payload)) + [ci]
    reg.payload = struct.pack('<%dh' % len(a), *a); reg.arraytype = 1
    cpos = ci
    return dict(car=car_node_name, parts='%sCar%02d' % (prefix, num), number=num, car_index=cpos)




def replace_car(db, car_path, name=None, price=None, mass=None, overrides=None, tires=None):
    """Re-use an existing car slot: keep the node, its DataPath and its place in FlatOut2/Cars (no car-limit problem),
    change its Name/Price/Mass and apply the overrides to its own Body/Engine/Gearbox/Suspension/Tires nodes.
    Part nodes that are shared with another car are cloned first so that the other car is not changed."""
    overrides = overrides or {}
    ci = db.index(car_path); cn = db.nodes[ci]
    shared = []
    for kind in PART_KINDS:
        ref = cn.find(kind).get()
        users = sum(1 for c in db.children(db.index('root/Data/Cars')) for k in db.children(c) if db.nodes[k].find(kind).get() == ref)
        if users > 1: shared.append(kind)
    for kind in shared:                       # clone a private copy (appended at the end of the Parts/<kind> group)
        src = db.nodes[db.nodes[ci].find(kind).get()]
        n = Node('%sRep%d' % (src.name, ci), 0); n.values = clone_values(src)
        pi = db.index('root/Data/Parts/' + kind); n.parent = pi
        insert_node(db, subtree_end(db, pi), n)
        ci = db.index(car_path); cn = db.nodes[ci]
        old = cn.find(kind); old.payload = Value.make(kind, T_NODE, db.index('root/Data/Parts/%s/%s' % (kind, n.name))).payload
    ci = db.index(car_path); cn = db.nodes[ci]
    for kind in PART_KINDS:
        node = db.nodes[cn.find(kind).get()]
        _apply(node, overrides.get(kind), kind)
        if kind == 'Tires' and tires: _apply(node, tires, 'Tires')
    if name: set_value(cn, 'Name', T_STRING, name)
    if price is not None: set_value(cn, 'Price', T_INT, int(price))
    if mass is not None: set_value(cn, 'Mass', 9, mass)
    _apply(cn, overrides.get('Car'), 'Car')
    dp = {v.name: v.get() for v in cn.values}['DataPath']
    return dict(car=cn.name, parts='existing', car_index=ci, data_path=dp, cloned_parts=shared)
