import os, sys, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from fo2db.fopdb import PDB
from fo2db.cars import check_dfs
import tuning
dbp, spec, wh = sys.argv[1:4]
db = PDB.load(dbp); n0 = len(db.nodes)
info = tuning.register(db, json.load(open(spec)), json.load(open(wh))['db'])
check_dfs(db)
raw = db.dump(); p = os.path.join(tempfile.mkdtemp(), 't.db'); open(p, 'wb').write(raw)
d2 = PDB.load(p); assert d2.dump() == raw and len(d2.nodes) == n0 + 6
car = d2.nodes[d2.index('root/Data/Cars/Professional/' + info['car'])]
tires = {v.name: v.get() for v in d2.nodes[car.find('Tires').get()].values}
assert tires['MeshId'] == 20 and tires['SkinId'] == 17
b = {v.name: v.get() for v in d2.nodes[car.find('Body').get()].values}
assert (b['FrontTraction'], b['RearTraction']) == (True, True)
print('OK tuning', info['car'], 'nodes', n0, '->', len(d2.nodes))
