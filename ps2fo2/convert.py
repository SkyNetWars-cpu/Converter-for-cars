#!/usr/bin/env python3
"""NFS ProStreet  ->  FlatOut 2 car converter.

usage: python3 convert.py --ps <ProStreet car dir> --donor <FO2 car dir (e.g. car_1)> --out <output dir> [options]
"""
import argparse, os, re, shutil, struct, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from psgeom import load_geometry, load_textures, find_marker
from fobgm import BGM, Material, VBuf, IBuf, Surface, Model, Mesh, Obj
from textures import decode_ps_texture, write_tga, write_dds_dxt3
from nfshash import binhash

Y0 = 0.115          # FO2 height of the wheel centre above the car origin (same as stock cars)
HUB_OFFSET = 0.12   # ProStreet wheel/brake meshes: origin is the hub face, tyre centre plane is 0.12 m outboard
IDENT = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]

def log(*a): print(*a, flush=True)

# ----------------------------------------------------------------------------------------------
# ProStreet helpers
# ----------------------------------------------------------------------------------------------
class PS:
    def __init__(self, folder, kit, lod):
        geo = [f for f in os.listdir(folder) if f.upper() == 'GEOMETRY.BIN'][0]
        tex = [f for f in os.listdir(folder) if f.upper() == 'TEXTURES.BIN'][0]
        log('reading', geo, '...')
        self.parts = load_geometry(os.path.join(folder, geo))
        self.tex = load_textures(os.path.join(folder, tex))
        self.prefix = [n for n in self.parts][0].split('_KIT')[0]       # e.g. R32
        self.kit = kit; self.lod = lod
        self.texnames = {}
        for h, t in self.tex.items():
            m = re.search(rb'[\x01-\x60]([A-Z0-9_]{4,})\x00', t['tail'][44:])
            self.texnames[h] = m.group(1).decode() if m else hex(h)
        self.carname = self.prefix
        # texture-name table from UCGT's name lists (data/ucgt_*.txt): car-local names are '<CAR>_<name>', generic names are bare
        self.hname = {}
        dd = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
        def rd(f):
            p = os.path.join(dd, 'ucgt_%s.txt' % f)
            return [l.strip() for l in open(p, errors='ignore') if l.strip() and not l.startswith(('#', '//'))] if os.path.exists(p) else []
        for t in rd('textures'): self.hname[binhash(self.prefix + '_' + t)] = t          # local: stored without the car prefix
        for f in ('gentextures', 'lighting', 'worldtextures'):
            for t in rd(f): self.hname.setdefault(binhash(t), t)
        self.hname[binhash(self.prefix + '_SKIN1')] = 'SKIN1'

    def slot_names(self, part, g):
        return [self.hname.get(part.texhashes[s], '?') for s in g.texslots if s != 255 and s < len(part.texhashes)]

    def get(self, base, kit=None):
        """Find part by base name (e.g. BODY) honouring kit and requested LOD (falls back to lower LODs)."""
        kit = self.kit if kit is None else kit
        order = 'ABCDE'
        start = order.index(self.lod)
        for l in list(order[start:]) + list(order[:start][::-1]):
            n = '%s_KIT%s_%s_%s' % (self.prefix, kit, base, l)
            if n in self.parts: return self.parts[n]
        return None

    def get_lod(self, base, lod):
        old = self.lod; self.lod = lod
        try: return self.get(base)
        finally: self.lod = old

    def local_tex(self, part, g):
        out = []
        for s in g.texslots:
            if s != 255 and s < len(part.texhashes) and part.texhashes[s] in self.tex:
                out.append(self.texnames[part.texhashes[s]])
        return out

# ----------------------------------------------------------------------------------------------
# FO2 builder
# ----------------------------------------------------------------------------------------------
class Builder:
    FMT = {0x2: (12, 0), 0x112: (32, 1), 0x152: (36, 2)}

    def __init__(self):
        self.bgm = BGM(); self.matidx = {}
        self.vbuf = {}      # flags -> bytearray
        self.ibuf = bytearray()
        self.surfaces = []  # (Surface, flags)
        self.models = []    # dict(name, surf[], pivot, crash)
        self.objects = []

    def material(self, mat):
        if mat.name in self.matidx: return self.matidx[mat.name]
        self.bgm.materials.append(mat); self.matidx[mat.name] = len(self.bgm.materials) - 1
        return self.matidx[mat.name]

    def add_surface(self, matname, flags, pos, nrm, uv, col, tris):
        """pos/nrm/uv/col arrays already in FO2 space & local coordinates, tris Mx3 (list mode)."""
        n = len(pos); stride = self.FMT[flags][0]
        vb = self.vbuf.setdefault(flags, bytearray())
        assert len(vb) % stride == 0
        base = len(vb) // stride
        if flags == 0x2:
            rec = pos.astype('<f4').tobytes()
        elif flags == 0x112:
            rec = np.concatenate([pos, nrm, uv], 1).astype('<f4').tobytes()
        else:
            a = np.zeros(n, dtype=[('p', '<f4', 3), ('n', '<f4', 3), ('c', 'u1', 4), ('t', '<f4', 2)])
            a['p'] = pos; a['n'] = nrm; a['c'] = col; a['t'] = uv; rec = a.tobytes()
        vb += rec
        idx = (tris.astype(np.int64) + base).reshape(-1)
        assert idx.max() < 65536, 'vertex stream too large for 16-bit indices'
        ioff = len(self.ibuf)
        self.ibuf += idx.astype('<u2').tobytes()
        s = Surface(); s.material = self.matidx[matname]; s.vcount = n; s.flags = flags
        s.polycount = len(tris); s.polymode = 4; s.nindices = len(idx)
        s.streams = [('V', flags, (base * stride)), ('I', 0, ioff)]
        self.surfaces.append(s)
        return len(self.surfaces) - 1

    def add_model(self, name, surfs, pivot, crash, verts_local_minmax):
        self.models.append(dict(name=name, surf=surfs, pivot=pivot, crash=crash, mm=verts_local_minmax))

    def finish(self, objects):
        b = self.bgm
        sidx = {}
        order = [f for f in (0x2, 0x112, 0x152) if f in self.vbuf]
        for i, f in enumerate(order):
            v = VBuf(); v.size = self.FMT[f][0]; v.flags = f; v.data = bytes(self.vbuf[f]); v.count = len(v.data) // v.size
            b.streams.append(v); sidx[f] = i
        ib = IBuf(); ib.data = bytes(self.ibuf); ib.count = len(ib.data) // 2; b.streams.append(ib); iidx = len(b.streams) - 1
        for s in self.surfaces:
            (_, f, vo), (_, _, io) = s.streams
            s.streams = [(sidx[f], vo), (iidx, io)]
            b.surfaces.append(s)
        for m in self.models:
            md = Model(); md.name = m['name']; md.surfaces = list(m['surf'])
            lo, hi = m['mm']
            md.center = [float(x) for x in (lo + hi) / 2]; md.radius = [float(x) for x in (hi - lo) / 2]
            md.fradius = float(np.linalg.norm(md.radius))
            b.models.append(md)
            me = Mesh(); me.name1 = m['name']; me.models = [len(b.models) - 1]
            me.matrix = list(IDENT); me.matrix[12:15] = [float(x) for x in m['pivot']]
            b.meshes.append(me)
        b.objects = objects
        return b

# ----------------------------------------------------------------------------------------------
# main conversion
# ----------------------------------------------------------------------------------------------
class Converter:
    def __init__(self, a):
        self.a = a
        self.ps = PS(a.ps, a.kit, a.lod)
        self.donor_dir = a.donor
        self.donor = BGM.load(os.path.join(a.donor, 'body.bgm'))
        self.dmat = {m.name: m for m in self.donor.materials}
        self.B = Builder()
        self.tex_out = {}        # filename -> PIL image
        self.report = []
        self.used = {}       # ps part name -> fo2 model
        self.cur = None

    # ---- coordinate system ------------------------------------------------------------------
    def setup_frame(self):
        ps = self.ps
        body = ps.get('BODY')
        tv = np.concatenate([g.pos for g in ps.get('WHEEL_TIRE_FRONT').groups])
        ext = tv.max(0) - tv.min(0)
        self.wheel_r = float(max(ext[0], ext[2]) / 2)
        self.tire_width = float(ext[1])
        a = self.a
        if a.front_axle_x is None or a.rear_axle_x is None:
            xf, xr = self.estimate_axles()
        xf = a.front_axle_x if a.front_axle_x is not None else xf
        xr = a.rear_axle_x if a.rear_axle_x is not None else xr
        self.xf, self.xr = xf, xr
        halfw = max(body.bounds[5], -body.bounds[1])
        self.track_f = a.track_front / 2 if a.track_front else 0.84 * halfw
        self.track_r = a.track_rear / 2 if a.track_rear else 0.845 * halfw
        self.zc = a.wheel_z if a.wheel_z is not None else self.wheel_r
        self.xc = (xf + xr) / 2 + 0.05
        log('axles x: front %.3f rear %.3f  wheelbase %.3f  tyre R %.3f W %.3f  half-tracks %.3f/%.3f' %
            (xf, xr, xf - xr, self.wheel_r, self.tire_width, self.track_f, self.track_r))
        self.report.append('wheelbase %.3f m, front half-track %.3f, rear %.3f, tyre radius %.3f, tyre width %.3f' %
                           (xf - xr, self.track_f, self.track_r, self.wheel_r, self.tire_width))

    def estimate_axles(self):
        """Fit the front wheel-arch circle to body geometry, derive the rear axle from the same circle."""
        ps = self.ps
        pts = []
        for n in ['BODY', 'FENDER_FRONT_LEFT', 'BUMPER_REAR', 'SKIRT_LEFT', 'BASE']:
            p = ps.get(n)
            if p is None: continue
            for g in p.groups:
                pts.append(g.pos[g.pos[:, 1] > 0.5])
        pts = np.concatenate(pts)
        rng = np.random.default_rng(1)
        def score(sel, cx, cz, r):
            d = np.abs(np.hypot(sel[:, 0] - cx, sel[:, 1] - cz) - r)
            return ((d < 0.01) & (sel[:, 1] > cz - 0.02)).sum()
        sel = pts[(pts[:, 0] > 0.9) & (pts[:, 0] < 1.9) & (pts[:, 2] < 0.85)][:, [0, 2]]
        best = (-1, None)
        for _ in range(60000):
            c = (rng.uniform(1.1, 1.6), rng.uniform(0.25, 0.40), rng.uniform(0.38, 0.48))
            s = score(sel, *c)
            if s > best[0]: best = (s, c)
        cx, cz, r = best[1]
        sel_r = pts[(pts[:, 0] < -0.7) & (pts[:, 0] > -1.9) & (pts[:, 2] < 0.85)][:, [0, 2]]
        cand = [(score(sel_r, x, cz, r), x) for x in np.arange(-1.7, -0.9, 0.005)]
        cand.sort(reverse=True)
        xr = cand[0][1]
        log('wheel-arch fit: front x=%.3f z=%.3f r=%.3f (score %d), rear x=%.3f (score %d)' % (cx, cz, r, best[0], xr, cand[0][0]))
        return cx, xr

    def T(self, v):
        """ProStreet world (x fwd, y left, z up) -> FO2 world (x right, y up, z fwd), origin shifted."""
        return np.stack([-v[:, 1], v[:, 2] - self.zc + Y0, v[:, 0] - self.xc], 1)

    @staticmethod
    def Tn(n):
        return np.stack([-n[:, 1], n[:, 2], n[:, 0]], 1)

    @staticmethod
    def Tl(v, mirror=False):
        """local (hub-origin) ProStreet -> FO2 local"""
        if mirror: v = v * np.array([1, -1, 1], np.float32)
        return np.stack([-v[:, 1], v[:, 2], v[:, 0]], 1)

    # ---- materials -------------------------------------------------------------------------
    def mat_from_donor(self, name, newname=None, tex=None):
        m = self.dmat[name]
        c = Material(); c.__dict__.update({k: (list(v) if isinstance(v, list) else v) for k, v in m.__dict__.items()})
        if newname: c.name = newname
        if tex: c.tex = [tex, '', '']
        return c

    def getmat(self, key):
        """key = logical material name. Returns FO2 material name (creating it)."""
        B = self.B
        if key in B.matidx: return key
        d = self.dmat
        if key in ('body', 'shadow', 'common', 'interior', 'window_left', 'window_right', 'window_rear', 'window_front',
                   'light_front_l', 'light_front_r', 'light_brake_l', 'light_brake_r', 'light_reverse_l', 'light_reverse_r',
                   'shear', 'shearspring', 'shearhock', 'scalespring', 'scaleshock'):
            m = self.mat_from_donor(key)
        elif key in ('engine', 'misc', 'trim', 'metal', 'headlight', 'brakelight'):
            m = self.mat_from_donor('interior', key, key + '.tga')
        elif key == 'rotor':
            m = self.mat_from_donor('interior', key, 'rotor.tga'); m.alpha = 1
        elif key == 'badging':
            m = self.mat_from_donor('interior', key, 'badging.tga'); m.alpha = 1
        else:
            raise KeyError(key)
        if key.startswith('light_'):
            pass
        B.material(m); return key

    def solid_tex(self, name, rgb):
        self.tex_out[name] = Image.new('RGBA', (16, 16), tuple(rgb) + (255,))

    def export_ps_texture(self, psname, outname):
        for h, n in self.ps.texnames.items():
            if n == psname:
                self.tex_out[outname] = decode_ps_texture(self.ps.tex[h]); return True
        return False

    # ---- classification --------------------------------------------------------------------
    LOCAL_MAP = {'MISC': 'misc', 'INTERIOR': 'interior', 'ENGINE': 'engine', 'BADGING': 'badging'}

    def classify(self, pname, part, g, paint_group):
        base = re.sub(r'^%s_KIT\w+?_' % self.ps.prefix, '', pname)
        base = re.sub(r'_[A-E]$', '', base)
        low = self.ps.local_tex(part, g)
        side = 'l' if 'LEFT' in base else ('r' if 'RIGHT' in base else '')
        if base.startswith('WINDOW'):
            if 'REAR' in base and not side: return 'window_rear'
            if 'FRONT' in base and not side: return 'window_front'
            return 'window_left' if side == 'l' else 'window_right'
        if 'GLASS' in base:
            if base.startswith('HEADLIGHT'): return 'light_front_' + side
            if base.startswith('BRAKELIGHT'): return 'light_brake_' + side
        for n in low:
            n2 = n.replace('%s_' % self.ps.prefix, '').replace('KIT%s_' % self.ps.kit, '')
            if n2 in self.LOCAL_MAP: return self.LOCAL_MAP[n2]
            if n2.startswith('HEADLIGHT') and not n2.startswith('HEADLIGHT_GLASS') and not n2.endswith('N'): return 'headlight'
            if n2.startswith('BRAKELIGHT') and not n2.startswith('BRAKELIGHT_GLASS'): return 'brakelight'
        if base.startswith('BRAKEROTOR'): return 'rotor'          # before the paint-group test: the rotor must never get the car paint
        if base.startswith('SEAT'): return 'interior'
        if g is paint_group: return 'body'
        if base.startswith(('BRAKE', 'EXHAUST')): return 'metal'
        return 'trim'

    def paint_group(self, part):
        """Choose the group that carries the car paint (3 distinct non-local texture slots; else largest unknown)."""
        best = None
        for g in part.groups:        # authoritative: the group that samples the car's SKIN texture
            if 'SKIN1' in self.ps.slot_names(part, g) and (best is None or g.nidx > best.nidx): best = g
        if best is not None: return best
        for g in part.groups:
            ids = [s for s in g.texslots if s != 255]
            if len(set(part.texhashes[s] for s in ids if s < len(part.texhashes))) >= 3 and not self.ps.local_tex(part, g):
                if best is None or g.nidx > best.nidx: best = g
        if best is None:
            cand = [g for g in part.groups if not self.ps.local_tex(part, g)]
            if cand: best = max(cand, key=lambda g: g.nidx)
        return best

    # ---- geometry emit ---------------------------------------------------------------------
    def gather(self, part_list, pivot_fo2, local_fn=None, force_paint=False, keep_ao=False, target=None):
        self.cur = target
        """Convert ProStreet parts to {material: (pos,nrm,uv,col,tris)} in FO2 local space."""
        acc = {}
        for part in part_list:
            if part is None: continue
            pg = self.paint_group(part)
            self.used[part.name] = self.cur
            for g in part.groups:
                key = self.classify(part.name, part, g, pg)
                if local_fn:
                    pos = local_fn(g.pos); nrm = local_fn(g.normal, normal=True)
                    flip = local_fn.mirror
                else:
                    pos = self.T(g.pos) - pivot_fo2; nrm = self.Tn(g.normal); flip = False
                col = g.color.copy() if keep_ao else np.full_like(g.color, 255)
                tris = g.idx[:, ::-1]                 # handedness changes (det -1) -> reverse winding
                if flip: tris = tris[:, ::-1]
                acc.setdefault(key, []).append((pos.astype(np.float32), nrm.astype(np.float32), g.uv, col, tris))
        out = {}
        for k, lst in acc.items():
            off = 0; P = []; N = []; U = []; C = []; Tt = []
            for pos, nrm, uv, col, tris in lst:
                P.append(pos); N.append(nrm); U.append(uv); C.append(col); Tt.append(tris + off); off += len(pos)
            out[k] = (np.concatenate(P), np.concatenate(N), np.concatenate(U), np.concatenate(C), np.concatenate(Tt))
        return out

    def emit_model(self, name, acc, pivot, crash):
        B = self.B; surfs = []; lo = np.full(3, 1e9); hi = np.full(3, -1e9)
        for key, (pos, nrm, uv, col, tris) in acc.items():
            self.getmat(key)
            flags = 0x152 if key == 'body' else 0x112
            if len(pos) > 65000: raise RuntimeError('%s/%s: too many vertices' % (name, key))
            nl = np.linalg.norm(nrm, axis=1, keepdims=True); nrm = nrm / np.maximum(nl, 1e-9)
            surfs.append(B.add_surface(key, flags, pos, nrm, uv, col, tris))
            lo = np.minimum(lo, pos.min(0)); hi = np.maximum(hi, pos.max(0))
        B.add_model(name, surfs, pivot, crash, (lo, hi))
        return lo + pivot, hi + pivot       # world bounds

    # ---- main --------------------------------------------------------------------------------
    def run(self):
        a, ps, B = self.a, self.ps, self.B
        self.setup_frame()
        G = ps.get
        zero = np.zeros(3)
        world_bounds = {}

        # tyre/hub placement (ProStreet world coordinates of hub-face origin)
        wheels = {}
        for n, (x, side, T) in {'fl': (self.xf, 1, self.track_f), 'fr': (self.xf, -1, self.track_f),
                                'rl': (self.xr, 1, self.track_r), 'rr': (self.xr, -1, self.track_r)}.items():
            wheels[n] = dict(ps=np.array([x, side * T, self.zc - self.a.ride_height]), side=side)
            wp = ps.get('WHEEL_TIRE_FRONT' if n[0] == 'f' else 'WHEEL_TIRE_REAR')
            mk = find_marker(wp, binhash('BRAKE_FRONT')) if wp is not None else None
            bo = mk[0] if mk else (0.0, 0.0, 0.0)        # brake origin relative to the wheel origin (wheel-local ProStreet axes)
            wheels[n]['brake_marker'] = bo
            # wheel origin is the hub face (tyre centre plane lies HUB_OFFSET outboard); right side is mirrored
            wheels[n]['hub_ps'] = np.array([x + bo[0], side * (T - HUB_OFFSET + bo[1]), self.zc - self.a.ride_height + bo[2]])
            wheels[n]['fo2'] = self.T(wheels[n]['ps'][None])[0]
            wheels[n]['hub_fo2'] = self.T(wheels[n]['hub_ps'][None])[0]
        self.wheels = wheels

        # --- static body model ---
        body_parts = [G(n) for n in ['BODY', 'BASE', 'SKIRT_LEFT', 'SKIRT_RIGHT', 'BRAKELIGHT_LEFT', 'BRAKELIGHT_RIGHT',
                                     'BRAKELIGHT_GLASS_LEFT', 'BRAKELIGHT_GLASS_RIGHT', 'WINDOW_FRONT',
                                     'WINDOW_REAR_LEFT', 'WINDOW_REAR_RIGHT', 'EXHAUST']]
        parts_body = [p for p in body_parts if p is not None]
        if not a.no_seats:
            # seats: ProStreet seat meshes sit at the origin -> place heuristically
            pass
        acc_body = self.gather(parts_body, zero, keep_ao=a.keep_ao, target='body')
        if not a.no_seats:
            for nm, side in (('SEAT_LEFT', 1), ('SEAT_RIGHT', -1)):
                p = G(nm)
                if p is None: continue
                off = np.array([a.seat_x, side * a.seat_y, a.seat_z], np.float32)
                self.used[p.name] = 'body'
                # seat vertices are local ps coords: redo through explicit transform
                acc_seat = {}
                for g in p.groups:
                    key = self.classify(p.name, p, g, None)
                    pos = self.T(g.pos + off); nrm = self.Tn(g.normal)
                    acc_seat.setdefault(key, []).append((pos.astype(np.float32), nrm.astype(np.float32), g.uv,
                                                         np.full_like(g.color, 255), g.idx[:, ::-1]))
                for key, lst in acc_seat.items():
                    for pos, nrm, uv, col, tris in lst:
                        if key in acc_body:
                            P0 = acc_body[key]; o = len(P0[0])
                            acc_body[key] = (np.concatenate([P0[0], pos]), np.concatenate([P0[1], nrm]), np.concatenate([P0[2], uv]),
                                             np.concatenate([P0[3], col]), np.concatenate([P0[4], tris + o]))
                        else:
                            acc_body[key] = (pos, nrm, uv, col, tris)
        wb = {}

        # --- shadow (from lowest LOD) - emitted after body so ordering matches stock cars? (stock: anywhere)
        # --- hinged / detachable panels ---
        PANELS = [
            # model name, [ps part bases], hinge/pivot mode
            ('hood',                ['HOOD'],                   'center'),
            ('trunk',               ['TRUNK', 'WINDOW_REAR'],   'center'),
            ('door_l',              ['DOOR_LEFT', 'WINDOW_FRONT_LEFT'],  'center'),
            ('door_r',              ['DOOR_RIGHT', 'WINDOW_FRONT_RIGHT'], 'center'),
            ('part_1_mask',         ['BUMPER_FRONT'],           'center'),
            ('part_12_bumper_rear', ['BUMPER_REAR'],            'center'),
            ('part_5_fender_l',     ['FENDER_FRONT_LEFT'],      'center'),
            ('part_6_fender_r',     ['FENDER_FRONT_RIGHT'],     'center'),
            ('part_9_mirror_l',     ['SIDEMIRROR_LEFT'],        'center'),
            ('part_10_mirror_r',    ['SIDEMIRROR_RIGHT'],       'center'),
            ('part_11_spoiler',     ['SPOILER'],                'center'),
            ('part_3_light_front_l', ['HEADLIGHT_LEFT', 'HEADLIGHT_GLASS_LEFT'],  'center'),
            ('part_4_light_front_r', ['HEADLIGHT_RIGHT', 'HEADLIGHT_GLASS_RIGHT'], 'center'),
        ]
        if a.no_spoiler: PANELS = [p for p in PANELS if p[0] != 'part_11_spoiler']

        # body model goes first (like stock) but we need panel bounds for dummies, compute everything then add in order
        models_order = []
        # exhaust tips for dummies (ps coords)
        self.world = {}
        panel_data = []
        for name, bases, mode in PANELS:
            plist = [G(b) for b in bases]
            plist = [p for p in plist if p is not None]
            if not plist: log('  (skip panel %s: parts not found)' % name); continue
            allv = np.concatenate([self.T(g.pos) for p in plist for g in p.groups])
            pivot = (allv.min(0) + allv.max(0)) / 2
            acc = self.gather(plist, pivot, keep_ao=a.keep_ao, target=name)
            panel_data.append((name, acc, pivot, allv.min(0), allv.max(0)))
            self.world[name] = (allv.min(0), allv.max(0))

        # body
        lo, hi = self.emit_model('body', acc_body, zero, True)
        self.world['body'] = (lo, hi)

        # panels
        for name, acc, pivot, mn, mx in panel_data:
            self.emit_model(name, acc, pivot, True)

        # engine
        eng = G('ENGINE')
        if eng is not None and not a.no_engine:
            acc = self.gather([eng], zero, keep_ao=a.keep_ao, target='engine_1')
            self.emit_model('engine_1', acc, zero, False)

        # wheel hubs (brake discs + calipers)
        for n in (('fl', 'fr', 'rl', 'rr') if a.ps_brakes else ()):
            front = n[0] == 'f'; side = wheels[n]['side']
            parts = [G('BRAKEROTOR_FRONT' if front else 'BRAKEROTOR_REAR'), G('BRAKE_FRONT' if front else 'BRAKE_REAR')]
            parts = [p for p in parts if p is not None]
            if not parts: continue
            def lf(v, normal=False, _m=(side < 0)):
                return self.Tl(v, _m)
            lf.mirror = side < 0
            acc = self.gather(parts, zero, local_fn=lf, keep_ao=False, target='wheelhub_' + n)
            self.emit_model('wheelhub_' + n, acc, wheels[n]['hub_fo2'], False)

        # shadow
        self.build_shadow()

        # donor-borrowed moving parts (suspension, springs, shocks, steering wheel)
        if not a.no_donor_parts:
            self.borrow_donor_parts()

        # dummies
        objs = self.build_objects()
        bgm = B.finish(objs)
        self.bgm = bgm
        return bgm

    # ---- shadow ---------------------------------------------------------------------------
    def build_shadow(self):
        B = self.B
        names = ['BODY', 'BASE', 'BUMPER_FRONT', 'BUMPER_REAR', 'HOOD', 'TRUNK', 'DOOR_LEFT', 'DOOR_RIGHT',
                 'FENDER_FRONT_LEFT', 'FENDER_FRONT_RIGHT', 'SKIRT_LEFT', 'SKIRT_RIGHT']
        P = []; T = []; off = 0
        for n in names:
            p = self.ps.get_lod(n, 'D')
            if p is None: continue
            self.used[p.name] = 'body_shadow'
            for g in p.groups:
                P.append(self.T(g.pos).astype(np.float32)); T.append(g.idx[:, ::-1] + off); off += len(g.pos)
        pos = np.concatenate(P); tris = np.concatenate(T)
        # shadow mesh must stay below 65k verts
        self.getmat('shadow')
        s = B.add_surface('shadow', 0x2, pos, None, None, None, tris)
        B.add_model('body_shadow', [s], np.zeros(3), False, (pos.min(0), pos.max(0)))

    # ---- donor parts ----------------------------------------------------------------------
    def borrow_donor_parts(self):
        d = self.donor; B = self.B
        dobj = {o.name1: o for o in d.objects}
        names = ([] if self.a.ps_brakes else ['wheelhub_fl', 'wheelhub_fr', 'wheelhub_rl', 'wheelhub_rr']) + ['susp_fl', 'susp_fr', 'susp_rl', 'susp_rr', 'shock_rl', 'shock_rr', 'steering_wheel_lo', 'coolingfan_1']
        for nm in names:
            mi = [i for i, m in enumerate(d.models) if m.name == nm]
            if not mi: continue
            m = d.models[mi[0]]; mesh = [x for x in d.meshes if x.name1 == nm][0]
            surfs = []
            lo = np.full(3, 1e9); hi = np.full(3, -1e9)
            for si in m.surfaces:
                s = d.surfaces[si]
                (vs, vo), (iss, io) = s.streams
                vb = d.streams[vs]; ib = d.streams[iss]; stride = vb.size
                v0 = vo // stride
                raw = np.frombuffer(vb.data, np.uint8)[vo:vo + s.vcount * stride].reshape(s.vcount, stride)
                idx = np.frombuffer(ib.data, '<u2')[io // 2:io // 2 + s.nindices].astype(np.int64) - v0
                if s.polymode == 5:    # strip -> list
                    t = []
                    for i in range(len(idx) - 2):
                        a_, b_, c_ = idx[i], idx[i + 1], idx[i + 2]
                        if a_ == b_ or b_ == c_ or a_ == c_: continue
                        t.append((a_, b_, c_) if i % 2 == 0 else (b_, a_, c_))
                    tris = np.array(t, np.int64)
                else:
                    tris = idx.reshape(-1, 3)
                mat = d.materials[s.material]
                self.getmat(mat.name) if mat.name in self.dmat else None
                f = s.flags
                if f == 0x112:
                    arr = np.frombuffer(raw.tobytes(), '<f4').reshape(-1, 8)
                    pos, nrm, uv = arr[:, 0:3].copy(), arr[:, 3:6].copy(), arr[:, 6:8].copy(); col = np.full((len(pos), 4), 255, np.uint8)
                else:
                    continue
                surfs.append(B.add_surface(mat.name, 0x112, pos, nrm, uv, col, tris))
                lo = np.minimum(lo, pos.min(0)); hi = np.maximum(hi, pos.max(0))
            pivot = np.array(mesh.matrix[12:15], float)
            tag = nm[-2:]
            if nm.startswith(('susp', 'shock', 'wheelhub')) and tag in self.wheels:
                dtire = dobj['placeholder_tire_' + tag]
                pivot = pivot + (self.wheels[tag]['fo2'] - np.array(dtire.matrix[12:15]))
            B.add_model(nm, surfs, pivot, False, (lo, hi))
        # donor textures needed by those parts
        for f in ('shock.tga', 'common.tga'):
            p = os.path.join(self.donor_dir, f)
            if os.path.exists(p): self.tex_out[f] = Image.open(p).convert('RGBA')

    # ---- dummies --------------------------------------------------------------------------
    def build_objects(self):
        a = self.a; d = self.donor; W = self.world; wheels = self.wheels
        pos = {}
        for n in wheels: pos['placeholder_tire_' + n] = wheels[n]['fo2']
        G = self.ps.get
        def wb(name): return W[name]
        # hinges
        if 'hood' in W:
            mn, mx = W['hood']; pos['hood_joint'] = np.array([0, mx[1] - 0.03, mn[2] + 0.02])
        if 'trunk' in W:
            mn, mx = W['trunk']; pos['trunk_joint'] = np.array([0, mx[1] - 0.02, mx[2] - 0.05])
        for s, nm in (('l', 'door_l'), ('r', 'door_r')):
            if nm in W:
                mn, mx = W[nm]; x = mn[0] if s == 'l' else mx[0]
                pos[nm + '_joint'] = np.array([x, (mn[1] + mx[1]) / 2, mx[2] - 0.02])
        # lights
        def center_of(base, face):
            p = G(base)
            if p is None: return None
            v = np.concatenate([self.T(g.pos) for g in p.groups]); c = (v.min(0) + v.max(0)) / 2
            if face == 'front': c[2] = v[:, 2].max()
            if face == 'rear': c[2] = v[:, 2].min()
            return c
        for s in 'lr':
            S = 'LEFT' if s == 'l' else 'RIGHT'
            c = center_of('HEADLIGHT_GLASS_' + S, 'front')
            if c is not None: pos['light_front_' + s] = c
            c = center_of('BRAKELIGHT_GLASS_' + S, 'rear')
            if c is not None:
                pos['light_brake_' + s] = c
                r = c.copy(); r[0] *= 0.6; r[1] -= 0.06; pos['light_reverse_' + s] = r
        # exhaust tips
        ex = G('EXHAUST')
        if ex is not None:
            v = np.concatenate([self.T(g.pos) for g in ex.groups]); tip = v[:, 2] < v[:, 2].min() + 0.06
            for s, sel in (('l', v[:, 0] < 0), ('r', v[:, 0] > 0)):
                t = v[tip & sel]
                if len(t): pos['exhaust_%s_dummy_1' % s] = t.mean(0)
        pos['engine_smoke_dummy'] = np.array([0.04, W['body'][1][1] * 0 + 0.45, self.xf - self.xc - 0.2])
        pos['engine_fire_dummy'] = pos['engine_smoke_dummy'] + np.array([-0.002, 0, 0])
        if 'part_12_bumper_rear' in W:
            mn, mx = W['part_12_bumper_rear']; pos['part_12_bumper_rear_attach_1'] = np.array([mx[0] - 0.03, mx[1] - 0.1, mx[2] - 0.03])
        if 'part_1_mask' in W:
            mn, mx = W['part_1_mask']; pos['part_1_mask_attach_1'] = np.array([mx[0] - 0.03, (mn[1] + mx[1]) / 2, mn[2] + 0.03])
        out = []
        have = {o.name1: o for o in d.objects}
        for o in d.objects:
            if o.name1 in pos:
                n = Obj(); n.name1 = o.name1; n.name2 = o.name2; n.flags = o.flags
                n.matrix = list(o.matrix); n.matrix[12:15] = [float(x) for x in pos[o.name1]]
                out.append(n)
            elif o.name1 == 'particle view 01':
                out.append(o)
        # anything computed but not in donor
        for k, v in pos.items():
            if k not in have:
                n = Obj(); n.name1 = k; n.name2 = ''; n.flags = 0xe0f9; n.matrix = list(IDENT); n.matrix[12:15] = [float(x) for x in v]
                out.append(n)
        self.dummy_pos = pos
        return out

# ----------------------------------------------------------------------------------------------
# crash.dat, textures, ini files
# ----------------------------------------------------------------------------------------------
def crumple(pos, nrm, strength, seed):
    """Procedural 'maximum damage' shape: push outward-facing vertices inwards with smooth noise."""
    rng = np.random.default_rng(seed)
    c = pos.mean(0)
    ph = rng.uniform(0, 6.28, (3,)); fr = rng.uniform(4, 9, (3,))
    n = (np.sin(pos[:, 0:1] * fr[0] + ph[0]) + np.sin(pos[:, 1:2] * fr[1] + ph[1]) + np.sin(pos[:, 2:3] * fr[2] + ph[2])) / 3
    depth = strength * (0.45 + 0.55 * (n * 0.5 + 0.5))
    dirn = -nrm * 0.7 + (c - pos) / np.maximum(np.linalg.norm(c - pos, axis=1, keepdims=True), 1e-6) * 0.3
    return pos + dirn * depth


def write_crash(bgm, path, mode):
    models = [(i, m) for i, m in enumerate(bgm.models) if getattr(m, 'crash', False)]
    out = bytearray(struct.pack('<I', len(models)))
    for i, m in models:
        out += m.name.encode() + b'_crash\0' + struct.pack('<I', len(m.surfaces))
        for si in m.surfaces:
            s = bgm.surfaces[si]; (vs, vo), _ = s.streams; vb = bgm.streams[vs]
            raw = vb.data[vo:vo + s.vcount * vb.size]
            arr = np.frombuffer(raw, np.uint8).reshape(s.vcount, vb.size)
            p = np.frombuffer(arr[:, :12].tobytes(), '<f4').reshape(-1, 3); n = np.frombuffer(arr[:, 12:24].tobytes(), '<f4').reshape(-1, 3)
            if mode == 'flat': cp = p.copy()
            else:
                cp = crumple(p, n, 0.10 if m.name in ('body', 'hood', 'trunk') else 0.07, hash(m.name) & 0xffff)
            rec = np.concatenate([p, cp, n, n], 1).astype('<f4')
            out += struct.pack('<II', s.vcount, len(raw)) + raw + rec.tobytes()
    open(path, 'wb').write(bytes(out))


def fmt3(v): return '{%.3f, %.3f, %.3f}' % tuple(v)


def write_body_ini(path, conv):
    W = conv.world
    lo, hi = W['body']
    if 'door_l' in W:
        belt = W['door_l'][0][1] + (W['door_l'][1][1] - W['door_l'][0][1]) * 0.55
    else:
        belt = lo[1] + (hi[1] - lo[1]) * 0.6
    cab_lo_z = conv.xr - conv.xc + 0.1
    cab_hi_z = conv.xf - conv.xc - 0.4
    cx = hi[0] * 0.75
    txt = ('CollisionFullMin\t = %s\nCollisionFullMax\t = %s\n\n'
           'CollisionBottomMin\t = %s\nCollisionBottomMax\t = %s\n\n'
           'CollisionTopMin\t\t = %s\nCollisionTopMax\t\t = %s\n') % (
        fmt3(lo), fmt3(hi), fmt3(lo), fmt3([hi[0], belt, hi[2]]),
        fmt3([-cx, belt, cab_lo_z]), fmt3([cx, hi[1], cab_hi_z]))
    open(path, 'w').write(txt)


def scale_camera(src, dst, k, dy):
    t = open(src).read()
    def rep(m):
        x, y, z = [float(v) for v in m.group(1).split(',')]
        return 'Offset={%.6f, %.6f, %.6f}' % (x * k, y * k + dy, z * k)
    open(dst, 'w').write(re.sub(r'Offset=\{([^}]*)\}', rep, t))


def rotor_texture(size=256):
    """Procedural brake-disc texture (the generic NFS ROTOR_00 is not in the car folder): the ProStreet rotor is a
    quad whose UV 0..1 spans the disc, so the disc is a circle of radius 0.5 with alpha outside it and in the centre hole."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32); x = (xx + 0.5) / size - 0.5; y = (yy + 0.5) / size - 0.5
    r = np.hypot(x, y); ang = np.arctan2(y, x)
    base = 150 + 40 * np.sin(r * 90) * (r > 0.2)                 # brushed rings
    holes = (np.abs(r - 0.36) < 0.022) & (np.cos(ang * 18) > 0.55)   # drilled holes
    holes |= (np.abs(r - 0.29) < 0.02) & (np.cos(ang * 18 + 1.0) > 0.55)
    g = np.where(r < 0.2, 70, base)                              # hub area darker
    g = np.where(r > 0.47, 95, g)                                # outer rim edge
    a = ((r <= 0.5) & (r > 0.12) & ~holes).astype(np.uint8) * 255
    rgb = np.stack([g, g, g * 1.02], -1).clip(0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, a]), 'RGBA')


def filter_panels(src, dst, models):
    """Keep only panel blocks whose name is an exported model (blocks are 'name = { ... }' at column 0)."""
    t = open(src, errors='replace').read()
    parts = re.split(r'\n(?=[A-Za-z_0-9]+\s*=\s*\n?\{)', t)
    out = []
    for p in parts:
        m = re.match(r'([A-Za-z_0-9]+)\s*=', p)
        if not m or m.group(1) in models or m.group(1) in ('body',): out.append(p)
    open(dst, 'w').write('\n'.join(out))


def paint_skin(path_base, rgb, size=1024):
    img = Image.new('RGBA', (size, size), tuple(rgb) + (255,))
    return img


def write_report(conv, bgm, out):
    import json
    ps = conv.ps; kit = 'KIT' + conv.a.kit
    rows = []
    why = [('_DRIVER_', 'replace: original FlatOut 2 driver must be used (workflow doc sec.2)'),
           ('WHEEL_TIRE', 'replace: wheels are built separately into shared/tire_N.bgm (wheels.py)'),
           ('BRAKE', 'replace: FO2 donor brake geometry is used (use --ps-brakes to export ProStreet brakes)'),
           ('ROLL_CAGE', 'review manually: not exported'), ('SPOILER', 'review manually: alternative spoiler variant not exported'),
           ('WINDTUNNEL', 'review manually: tuning variant not exported'), ('UNIVERSAL', 'review manually: not exported')]
    for n, p in sorted(ps.parts.items()):
        if '_%s_' % kit not in n: continue
        base = n
        if re.search(r'_T\d_[A-E]$', n): reason = 'skip: tuning variant (_T#)'; tgt = None
        elif not n.endswith('_' + conv.a.lod) and n in conv.used and conv.used[n] != 'body_shadow': reason = ''; tgt = conv.used[n]
        elif n in conv.used: tgt = conv.used[n]; reason = 'keep and convert' + (' (shadow, LOD D)' if tgt == 'body_shadow' else '')
        elif re.search(r'_[B-E]$', n): reason = 'skip: lower LOD (%s)' % n[-1]; tgt = None
        else:
            tgt = None; reason = 'review manually: not mapped'
            for k, v in why:
                if k in n or (k.strip('_') in n): reason = v; break
        if tgt and reason == '': reason = 'keep and convert'
        rows.append(dict(source=n, target=tgt, decision=reason))
    heur = ['axle positions estimated from wheel-arch circle fit (front x=%.3f, rear x=%.3f)' % (conv.xf, conv.xr),
            'seat positions heuristic (seat-x/y/z options)' if not conv.a.no_seats else 'seats omitted',
            'joint / light / exhaust / smoke dummy positions computed from geometry; rotation copied from donor',
            'skin1-5 are generated flat colour placeholders (ProStreet has no paint texture)',
            'crash.dat is PROCEDURAL (%s), not authentic damage data' % conv.a.crash,
            'suspension, shocks%s, steering wheel, cooling fan are donor-derived' % ('' if conv.a.ps_brakes else ', wheel hubs/brakes'),
            'ProStreet driver not imported; FlatOut 2 driver is not part of body.bgm',
            'flatout2.db is changed by pipeline.py / tuning.py, not by convert.py',
            'output verified structurally and by orthographic renders only - NOT game-verified']
    man = dict(source=conv.a.ps, donor=conv.a.donor, options={k: v for k, v in vars(conv.a).items()},
               parts=rows, heuristics=heur, models=[m.name for m in bgm.models], materials=[m.name for m in bgm.materials],
               files=sorted(os.listdir(out)),
               frame=dict(front_axle_x=conv.xf, rear_axle_x=conv.xr, track_front=conv.track_f * 2, track_rear=conv.track_r * 2,
                          wheel_z=conv.zc, ride_height=conv.a.ride_height, xc=conv.xc, wheel_radius=conv.wheel_r,
                          tire_width=conv.tire_width, y0=Y0))
    json.dump(man, open(os.path.join(out, 'conversion_report.json'), 'w'), indent=1, default=str)
    with open(os.path.join(out, 'CONVERSION_REPORT.txt'), 'a') as f:
        f.write('\nHEURISTICS / SUBSTITUTIONS\n' + '\n'.join(' - ' + h for h in heur) + '\n\nPARTS\n')
        for r in rows: f.write('%-60s -> %-22s %s\n' % (r['source'], r['target'] or '-', r['decision']))


def main():
    ap = argparse.ArgumentParser(description='NFS ProStreet -> FlatOut 2 car converter')
    ap.add_argument('--ps', required=True, help='folder with GEOMETRY.BIN / TEXTURES.BIN of the ProStreet car')
    ap.add_argument('--donor', required=True, help='stock FlatOut 2 car folder used as template (e.g. data/cars/car_1)')
    ap.add_argument('--out', required=True, help='output car folder')
    ap.add_argument('--kit', default='00'); ap.add_argument('--lod', default='A', choices=list('ABCDE'))
    ap.add_argument('--color', default='200,30,30', help='body paint r,g,b (also: --colors for skins 1-5 separated by ;)')
    ap.add_argument('--colors', default=None)
    ap.add_argument('--keep-ao', action='store_true', help='bake ProStreet ambient-occlusion vertex colours into the body')
    ap.add_argument('--front-axle-x', type=float, default=None); ap.add_argument('--rear-axle-x', type=float, default=None)
    ap.add_argument('--track-front', type=float, default=None); ap.add_argument('--track-rear', type=float, default=None)
    ap.add_argument('--wheel-z', type=float, default=None)
    ap.add_argument('--ride-height', type=float, default=0.0, help='lower the wheels by this many metres relative to the body (ground clearance); the NFS model has the body bottom at tyre-bottom level')
    ap.add_argument('--seat-x', type=float, default=0.05); ap.add_argument('--seat-y', type=float, default=0.36)
    ap.add_argument('--seat-z', type=float, default=0.17)
    ap.add_argument('--no-seats', action='store_true'); ap.add_argument('--no-spoiler', action='store_true')
    ap.add_argument('--no-engine', action='store_true'); ap.add_argument('--no-donor-parts', action='store_true')
    ap.add_argument('--donor-brakes', action='store_true', help='use FlatOut 2 donor brakes for wheelhub_* (default: ProStreet/Undercover brakes stay with the car)')
    ap.add_argument('--crash', choices=['flat', 'crumple'], default='crumple')
    a = ap.parse_args()
    a.ps_brakes = not a.donor_brakes

    os.makedirs(a.out, exist_ok=True)
    c = Converter(a)
    bgm = c.run()
    # crash flag
    crashset = {'body', 'hood', 'trunk', 'door_l', 'door_r'} | {m.name for m in bgm.models if m.name.startswith('part_')}
    for m in bgm.models: m.crash = m.name in crashset
    open(os.path.join(a.out, 'body.bgm'), 'wb').write(bgm.dump())
    write_crash(bgm, os.path.join(a.out, 'crash.dat'), a.crash)

    # ---- textures
    d = a.donor
    for f in ('common.tga', 'lights.tga', 'windows.tga', 'shock.tga', 'interior.tga'):
        if os.path.exists(os.path.join(d, f)): c.tex_out.setdefault(f, Image.open(os.path.join(d, f)).convert('RGBA'))
    for psn, out in (('MISC', 'misc.tga'), ('INTERIOR', 'interior.tga'), ('ENGINE', 'engine.tga'), ('BADGING', 'badging.tga'),
                     ('HEADLIGHT_OFF', 'headlight.tga'), ('BRAKELIGHT_OFF', 'brakelight.tga')):
        for h, n in c.ps.texnames.items():
            if n.endswith('_' + psn) or n.endswith('KIT%s_%s' % (a.kit, psn)):
                try: c.tex_out[out] = decode_ps_texture(c.ps.tex[h]).convert('RGBA'); break
                except Exception as e: log('texture', n, 'failed:', e)
    c.solid_tex('trim.tga', (30, 30, 32)); c.solid_tex('metal.tga', (120, 120, 125)); c.tex_out['rotor.tga'] = rotor_texture()
    used = {t for m in bgm.materials for t in m.tex if t}
    for name, img in c.tex_out.items():
        if name in used or name in ('shock.tga', 'common.tga', 'lights.tga'):
            write_tga(img, os.path.join(a.out, name))
    for name in used:
        if name.endswith('.tga') and not os.path.exists(os.path.join(a.out, name)) and name != 'skin1.tga':
            log('WARNING: texture missing:', name)
    cols = [tuple(int(x) for x in s.split(',')) for s in (a.colors.split(';') if a.colors else [a.color])]
    default = [(200, 30, 30), (30, 70, 200), (240, 200, 30), (240, 240, 240), (25, 25, 25)]
    while len(cols) < 5: cols.append(default[len(cols)])
    for i, col in enumerate(cols[:5], 1):
        img = paint_skin(None, col)
        write_dds_dxt3(img, os.path.join(a.out, 'skin%d.dds' % i))
        write_dds_dxt3(Image.blend(img, Image.new('RGBA', img.size, (40, 35, 30, 255)), 0.55), os.path.join(a.out, 'skin%d_damaged.dds' % i))
    write_dds_dxt3(paint_skin(None, (230, 230, 230)), os.path.join(a.out, 'skinai1.dds'))
    write_dds_dxt3(paint_skin(None, (120, 120, 120)), os.path.join(a.out, 'skinai1_damaged.dds'))

    # ---- ini files
    write_body_ini(os.path.join(a.out, 'body.ini'), c)
    k = (c.xf - c.xr) / 2.58
    scale_camera(os.path.join(d, 'camera.ini'), os.path.join(a.out, 'camera.ini'), k, 0)
    scale_camera(os.path.join(d, 'splitcamera.ini'), os.path.join(a.out, 'splitcamera.ini'), k, 0)
    import inifiles
    c.report += inifiles.fix_panels(os.path.join(d, 'panels.ini'), os.path.join(a.out, 'panels.ini'), bgm)
    c.report += inifiles.write_lights(os.path.join(a.out, 'lights.ini'), bgm)
    shutil.copy(os.path.join(d, 'tires.ini'), os.path.join(a.out, 'tires.ini'))
    with open(os.path.join(a.out, 'CONVERSION_REPORT.txt'), 'w') as f:
        f.write('\n'.join(c.report) + '\n')
        f.write('models: ' + ', '.join(m.name for m in bgm.models) + '\n')
        f.write('materials: ' + ', '.join(m.name for m in bgm.materials) + '\n')
    write_report(c, bgm, a.out)
    log('done ->', a.out, ' models:', len(bgm.models), ' surfaces:', len(bgm.surfaces))


if __name__ == '__main__':
    main()
