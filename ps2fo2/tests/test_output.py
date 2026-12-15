"""Structural checks for a converted car folder: python3 -I tests/test_output.py <car_folder>"""
import sys, os, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import numpy as np
from fobgm import BGM

def main(folder):
    raw = open(os.path.join(folder, 'body.bgm'), 'rb').read()
    b = BGM.load(os.path.join(folder, 'body.bgm'))
    assert b.dump() == raw, 'BGM round trip differs'
    names = {m.name for m in b.models}
    for req in ('body', 'body_shadow', 'hood', 'door_l', 'door_r', 'trunk'):
        assert req in names, 'missing model ' + req
    assert len(b.meshes) == len(b.models)
    for s in b.surfaces:
        (vs, vo), (i_s, io) = s.streams; vb, ib = b.streams[vs], b.streams[i_s]
        v0 = vo // vb.size
        idx = np.frombuffer(ib.data, '<u2')[io // 2:io // 2 + s.nindices]
        assert idx.min() >= v0 and idx.max() < v0 + s.vcount, 'index out of surface range'
        assert v0 + s.vcount <= vb.count
    for m in b.materials:
        for t in m.tex:
            if t and t != 'skin1.tga': assert os.path.exists(os.path.join(folder, t)), 'missing texture ' + t
    # crash.dat
    d = open(os.path.join(folder, 'crash.dat'), 'rb').read(); n = struct.unpack_from('<I', d, 0)[0]; p = 4
    for _ in range(n):
        e = d.index(b'\0', p); p = e + 1; ns = struct.unpack_from('<I', d, p)[0]; p += 4
        for _ in range(ns):
            nv, nb = struct.unpack_from('<II', d, p); p += 8 + nb + nv * 48
    assert p == len(d), 'crash.dat size mismatch'
    for f in ('skin1.dds', 'body.ini', 'lights.ini', 'panels.ini', 'camera.ini', 'tires.ini'):
        assert os.path.exists(os.path.join(folder, f)), f
    print('OK:', len(b.models), 'models,', len(b.surfaces), 'surfaces,', n, 'crash models')
main(sys.argv[1])
