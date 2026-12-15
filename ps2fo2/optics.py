#!/usr/bin/env python3
"""Shared lights atlas generator (FlatOut 2 lights / lights_damaged / lights_glow / lights_glowlit).

Meaning of the four FO2 textures (confirmed by the author):
  lights          optics without light (no glow painted)
  lights_damaged  broken lights
  lights_glow     running lights, always on at night (dim)
  lights_glowlit  switched on by the brake pedal (bright)
All four share one cell layout, so one cell == the same rectangle in every file.

Per NFS car we take the optics textures from TEXTURES.BIN (outer headlight glass HEADLIGHT_GLASS_* is NOT transferred):
  HEAD         HEADLIGHT_ON (+_OFF if the car has it), HEADLIGHT_DAMAGE0
  BRAKE        BRAKELIGHT_OFF / _ON / _DAMAGE0
  BRAKE_GLASS  BRAKELIGHT_GLASS_OFF / _ON / _DAMAGE0
Cells are scaled by --scale (default 0.5), packed into master canvases (default 2048x2048) with a persistent
registry (registry.json): old cars never move, identical optics are stored once, a new canvas is started when full.
The master is only our source; export() resizes it to any size (UVs are fractions, so nothing else changes).

usage:  python3 optics.py --ps <NFS car dir> --reg <registry dir> [--size 2048] [--scale 0.5] [--export 1024]
"""
import argparse, hashlib, json, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textures import decode_ps_texture, write_dds_dxt3

STATES = ('lights', 'damaged', 'glow', 'glowlit')
GLOW_HEAD, GLOW_BRAKE_DIM = 0.40, 0.25     # brightness of the dim "running light" versions (author agreed to ~40%)

# logical cell -> NFS texture names (without KITxx_), per state; None = not available
CELLS = {
    'HEAD':        dict(off='HEADLIGHT_OFF',       on='HEADLIGHT_ON',       dmg='HEADLIGHT_DAMAGE0', on_glow=GLOW_HEAD, on_glowlit=GLOW_HEAD),
    'BRAKE':       dict(off='BRAKELIGHT_OFF',      on='BRAKELIGHT_ON',      dmg='BRAKELIGHT_DAMAGE0', on_glow=GLOW_BRAKE_DIM, on_glowlit=1.0),
    'BRAKE_GLASS': dict(off='BRAKELIGHT_GLASS_OFF', on='BRAKELIGHT_GLASS_ON', dmg='BRAKELIGHT_GLASS_DAMAGE0', on_glow=0.0, on_glowlit=1.0),   # reverse-lamp glass: dark in glow, lit only in glowlit
}


def nfs_textures(ps):
    """name (without KITxx_) -> PIL RGBA image, for every optics texture of the car."""
    out = {}
    for h, t in ps.tex.items():
        n = ps.hname.get(h) or ps.texnames.get(h) or ''
        n = n.split('_', 1)[1] if n.startswith('KIT') else n
        if 'LIGHT' in n and 'HEADLIGHT_GLASS' not in n:
            out[n] = decode_ps_texture(t).convert('RGBA')
    return out


def dim(img, k):
    a = np.asarray(img.convert('RGBA'), dtype=np.float32).copy()
    a[..., :3] *= k
    return Image.fromarray(a.clip(0, 255).astype(np.uint8), 'RGBA')


def black(size): return Image.new('RGBA', size, (0, 0, 0, 255))


def make_cell(tex, spec, scale):
    """-> (size, {state: RGBA image}, notes) or None if the car has none of the textures."""
    got = {k: tex.get(spec[k]) for k in ('off', 'on', 'dmg')}
    if not any(got.values()): return None
    ref = next(v for v in (got['on'], got['off'], got['dmg']) if v is not None)
    big = max((v.size for v in got.values() if v is not None), key=lambda s: s[0] * s[1])
    w = max(8, int(round(big[0] * scale / 4)) * 4); h = max(8, int(round(big[1] * scale / 4)) * 4)
    rs = lambda im: im.resize((w, h), Image.LANCZOS)
    notes = []
    on = rs(got['on']) if got['on'] is not None else None
    off = rs(got['off']) if got['off'] is not None else None
    if off is None and on is not None:
        off = dim(on, 0.25); notes.append('%s missing: unlit version derived from ON (25%%)' % spec['off'])
    if on is None and off is not None:
        on = off; notes.append('%s missing: ON = OFF' % spec['on'])
    dmg = rs(got['dmg']) if got['dmg'] is not None else off
    if got['dmg'] is None: notes.append('%s missing: damaged = unlit' % spec['dmg'])
    imgs = {'lights': off, 'damaged': dmg,
            'glow': dim(on, spec['on_glow']), 'glowlit': dim(on, spec['on_glowlit'])}
    for k in ('glow', 'glowlit'):                       # glow files carry no alpha
        a = np.asarray(imgs[k]).copy(); a[..., 3] = 255; imgs[k] = Image.fromarray(a, 'RGBA')
    return (w, h), imgs, notes


class Atlas:
    def __init__(self, folder, size=2048):
        self.dir = folder; os.makedirs(folder, exist_ok=True)
        self.size = size
        self.regp = os.path.join(folder, 'registry.json')
        self.reg = json.load(open(self.regp)) if os.path.exists(self.regp) else dict(size=size, cells={}, cars={}, shelves={})
        self.size = self.reg['size']
        self.canv = {}                                   # (atlas, state) -> PIL image

    # --- canvases -----------------------------------------------------------------------
    def _canvas(self, a, st):
        if (a, st) not in self.canv:
            p = os.path.join(self.dir, 'lights_master_%d_%s.png' % (a, st))
            if os.path.exists(p): im = Image.open(p).convert('RGBA')
            else: im = Image.new('RGBA', (self.size, self.size), (0, 0, 0, 0 if st in ('lights', 'damaged') else 255))
            self.canv[(a, st)] = im
        return self.canv[(a, st)]

    def _alloc(self, w, h):
        """shelf packer; shelves persist in the registry. -> (atlas, x, y)"""
        S = self.size; sh = self.reg['shelves']
        a = 0
        while True:
            shelves = sh.setdefault(str(a), [])           # each shelf: [y, height, used_width]
            for s in shelves:
                if h <= s[1] and s[2] + w <= S:
                    x = s[2]; s[2] += w; return a, x, s[0]
            y = (shelves[-1][0] + shelves[-1][1]) if shelves else 0
            if y + h <= S:
                shelves.append([y, h, w]); return a, 0, y
            a += 1

    def add_car(self, car, tex, scale=0.5):
        report = dict(car=car, cells={}, notes=[])
        self.reg['cars'][car] = {}
        for cell, spec in CELLS.items():
            made = make_cell(tex, spec, scale)
            if made is None: continue
            (w, h), imgs, notes = made
            key = hashlib.sha1(b''.join(imgs[s].tobytes() for s in STATES) + bytes([w // 4, h // 4])).hexdigest()[:16]
            if key in self.reg['cells']:
                c = self.reg['cells'][key]; report['notes'].append('%s: identical to an existing cell (reused)' % cell)
            else:
                a, x, y = self._alloc(w, h)
                c = dict(atlas=a, x=x, y=y, w=w, h=h)
                self.reg['cells'][key] = c
                for st in STATES: self._canvas(a, st).paste(imgs[st], (x, y))
            self.reg['cars'][car][cell] = key
            S = self.size
            report['cells'][cell] = dict(atlas=c['atlas'], px=[c['x'], c['y'], c['w'], c['h']],
                                         uv=[c['x'] / S, c['y'] / S, (c['x'] + c['w']) / S, (c['y'] + c['h']) / S])
            report['notes'] += ['%s: %s' % (cell, n) for n in notes]
        return report

    def save(self):
        for (a, st), im in self.canv.items(): im.save(os.path.join(self.dir, 'lights_master_%d_%s.png' % (a, st)))
        json.dump(self.reg, open(self.regp, 'w'), indent=1)

    def export(self, out, size=None):
        """master canvases -> lights[_N].dds / lights_damaged / lights_glow / lights_glowlit at the requested size."""
        os.makedirs(out, exist_ok=True)
        names = dict(lights='lights', damaged='lights_damaged', glow='lights_glow', glowlit='lights_glowlit')
        n_atlas = len(self.reg['shelves']) or 1
        for a in range(n_atlas):
            for st in STATES:
                im = self._canvas(a, st)
                if size and size != self.size: im = im.resize((size, size), Image.LANCZOS)
                fn = names[st] + ('' if a == 0 else '_%d' % (a + 1)) + '.dds'
                write_dds_dxt3(im, os.path.join(out, fn))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ps', required=True); ap.add_argument('--reg', required=True)
    ap.add_argument('--size', type=int, default=2048); ap.add_argument('--scale', type=float, default=0.5)
    ap.add_argument('--car'); ap.add_argument('--kit', default='00'); ap.add_argument('--lod', default='A')
    ap.add_argument('--export', type=int, help='also write lights*.dds into <reg>/export at this size')
    a = ap.parse_args()
    from convert import PS
    ps = PS(a.ps, a.kit, a.lod)
    atl = Atlas(a.reg, a.size)
    rep = atl.add_car(a.car or ps.prefix, nfs_textures(ps), a.scale)
    atl.save()
    json.dump(rep, open(os.path.join(a.reg, 'optics_%s.json' % rep['car']), 'w'), indent=1)
    if a.export: atl.export(os.path.join(a.reg, 'export'), a.export)
    print(json.dumps(rep, indent=1))


if __name__ == '__main__':
    main()
