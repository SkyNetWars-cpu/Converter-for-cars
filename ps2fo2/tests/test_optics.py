import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from PIL import Image
import optics
d = tempfile.mkdtemp()
def tex(c):
    return {n: Image.new('RGBA', (256, 128), c) for n in ('HEADLIGHT_ON', 'HEADLIGHT_DAMAGE0', 'BRAKELIGHT_OFF', 'BRAKELIGHT_ON', 'BRAKELIGHT_DAMAGE0')}
a = optics.Atlas(d, 512)
r1 = a.add_car('A', tex((200, 0, 0, 255)), 0.5)
r2 = a.add_car('B', tex((200, 0, 0, 255)), 0.5)          # identical optics -> reused, same cells
assert r1['cells'] == r2['cells'], 'dedupe failed'
r3 = a.add_car('C', tex((0, 200, 0, 255)), 0.5)
rects = [tuple(c['px']) + (c['atlas'],) for c in (r1['cells'] | {('3' + k): v for k, v in r3['cells'].items()}).values()]
for i, p in enumerate(rects):
    for q in rects[i + 1:]:
        if p[4] == q[4]: assert p[0] + p[2] <= q[0] or q[0] + q[2] <= p[0] or p[1] + p[3] <= q[1] or q[1] + q[3] <= p[1], 'overlap'
a.save(); b = optics.Atlas(d)                              # registry persists, old cells keep their place
assert b.reg['cars']['A'] == a.reg['cars']['A']
for i in range(40): a.add_car('X%d' % i, tex((i * 5, 50, 50, 255)), 1.0)   # fill -> second canvas starts
assert len(a.reg['shelves']) >= 2
print('OK optics, canvases:', len(a.reg['shelves']))
