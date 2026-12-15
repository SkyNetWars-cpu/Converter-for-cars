import sys, os, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from fo2db.fopdb import PDB, T_NODE
from fo2db.cars import add_car, check_dfs
src = sys.argv[1]
db = PDB.load(src); check_dfs(db)
n0 = len(db.nodes)
r = add_car(db, 'root/Data/Cars/Amateur/Car01', 'Amateur', 'TEST ONE', 'data/Cars/Car_46/', price=15000,
            overrides={'Engine': {'PeakPower': [150.0, 200.0]}, 'Gearbox': {'NumGears': 6}}, tires={'MeshId': 100, 'SkinId': 100})
r2 = add_car(db, 'root/Data/Cars/Beginner/Car02', 'Beginner', 'TEST TWO', 'data/Cars/Car_47/')
print(r, r2, 'nodes', n0, '->', len(db.nodes))
check_dfs(db)
out = db.dump(); open(sys.argv[2], 'wb').write(out)
d2 = PDB.load(sys.argv[2]); assert d2.dump() == out
check_dfs(d2)
# every NODE ref resolves; every pre-existing path still has identical values
orig = PDB.load(src)
def snap(d):
    m = {}
    for i, n in enumerate(d.nodes):
        vals = []
        for v in n.values:
            g = v.get()
            if v.type == T_NODE: g = [d.path(x) for x in (g if isinstance(g, list) else [g])]
            vals.append((v.name, v.type, str(g)))
        m[d.path(i)] = vals
    return m
a, b = snap(orig), snap(d2)
changed = [p for p in a if a[p] != b.get(p)]
added = [p for p in b if p not in a]
print('changed existing:', changed); print('added:', added)
reg = d2.nodes[d2.index('root/FlatOut2/Cars')].find('Car').get()
print('registered cars', len(reg), [d2.path(x) for x in reg[-2:]])
c = d2.nodes[d2.index('root/Data/Cars/Amateur/Car47')] if 'root/Data/Cars/Amateur/Car47' in b else None
for p in added:
    if p.endswith('Car46') and 'Cars' in p:
        for v in d2.nodes[d2.index(p)].values:
            if v.name in ('Name','DataPath','Body','Tires','Price'): print(' ', v.name, d2.path(v.get()) if v.type == T_NODE else v.get())
print('Tires', [ (v.name, v.get()) for v in d2.nodes[d2.index('root/Data/Parts/Tires/RaceCar46')].values if v.name in ('MeshId','SkinId')])
print('Engine PeakPower', d2.nodes[d2.index('root/Data/Parts/Engine/RaceCar46')].find('PeakPower').get(), 'gears', d2.nodes[d2.index('root/Data/Parts/Gearbox/RaceCar46')].find('NumGears').get())
