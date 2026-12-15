import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import numpy as np, wheels, fobgm
from convert import PS
ps = PS(sys.argv[1], '00', 'A')
b, info = wheels.build(ps, 20, 17)
names = [m.name for m in b.models]
assert names == ['tire_fl_shadow', 'tire_fr_shadow', 'tire_rr_shadow', 'tire_rl_shadow', 'tire_rr', 'tire_fr', 'tire_fl', 'tire_rl'], names
assert max(s.vcount for s in b.surfaces) < 65536
raw = b.dump()
p = os.path.join(tempfile.mkdtemp(), 't.bgm'); open(p, 'wb').write(raw)
assert fobgm.BGM.load(p).dump() == raw
print('OK wheels', info['db'])
