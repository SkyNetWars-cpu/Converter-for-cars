#!/usr/bin/env python3
"""Batch mode: a folder of NFS cars -> previews, manifest, confidence, review queue -> export of the approved ones.

  vs batch scan   --in <folder with NFS car folders> --work <work dir> --donor <FO2 car dir>   convert every car to a preview, write manifest.json
  vs batch export --work <work dir> --db flatout2.db --out <out dir>                          export every APPROVED car (wheels, optics, DB) in one go
  vs studio --work <work dir> --donor <FO2 car dir>                                           GUI: look at the cars, fix them, approve, export

Work dir:  manifest.json  +  cars/<id>/{car/ (preview body), tire.bgm, report.json}  +  optics_reg/ (shared lights registry)
Car status: new -> auto_ok | review | error  ->  approved | rejected  ->  exported
A car whose confidence is below 0.75 or that has hand-check items is put in 'review' - the program never exports unseen cars.
"""
import argparse, io, contextlib, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DEFAULT_SPEC = dict(drive='RWD', gears=6, hp=300, torque_nm=380, redline_rpm=7000, peak_power_rpm=6300,
                    mass_kg=1400, vmax_kmh=250, price=30000, sport=0.10)
CLASSES = ['Beginner', 'Amateur', 'Professional', 'Bonus']      # = Derby / Race / Street / Bonus
PARAM_KEYS = ('front_axle_x', 'rear_axle_x', 'track_front', 'track_rear', 'wheel_z', 'ride_height')


def mpath(work): return os.path.join(work, 'manifest.json')


def load(work):
    return json.load(open(mpath(work))) if os.path.exists(mpath(work)) else dict(donor=None, cars=[])


def save(work, m):
    os.makedirs(work, exist_ok=True)
    tmp = mpath(work) + '.tmp'; json.dump(m, open(tmp, 'w'), indent=1, ensure_ascii=False); os.replace(tmp, mpath(work))


def find_cars(folder):
    """sub-folders (or the folder itself) that hold GEOMETRY.BIN"""
    out = []
    for dp, dn, fn in os.walk(folder):
        if any(f.upper() == 'GEOMETRY.BIN' for f in fn): out.append(dp); dn[:] = []
    return sorted(out)


def car_id(path):
    return re.sub(r'[^A-Za-z0-9_-]+', '_', os.path.basename(path.rstrip('/\\'))) or 'car'


def confidence(rep):
    """-> (score 0..1, [reasons])"""
    s, why = 1.0, []
    parts = rep.get('parts', []); fr = rep.get('frame', {})
    rv = [p for p in parts if str(p.get('decision', '')).startswith('review manually')]
    if rv: s -= min(0.25, 0.05 * len(rv)); why.append('%d part(s) not exported, check: %s' % (len(rv), ', '.join(p['source'] for p in rv[:4])))
    kept = [p for p in parts if p.get('target')]
    if len(kept) < 20: s -= 0.25; why.append('only %d parts exported (few for a car)' % len(kept))
    r = fr.get('wheel_radius', 0)
    if not 0.25 <= r <= 0.45: s -= 0.3; why.append('wheel radius %.3f m looks wrong' % r)
    wb = fr.get('front_axle_x', 0) - fr.get('rear_axle_x', 0)
    if not 2.2 <= wb <= 3.3: s -= 0.3; why.append('wheelbase %.2f m looks wrong (axle estimate)' % wb)
    tf, tr = fr.get('track_front', 0), fr.get('track_rear', 0)
    if not (1.2 <= tf <= 1.9 and 1.2 <= tr <= 1.9): s -= 0.25; why.append('track %.2f/%.2f m looks wrong' % (tf, tr))
    elif abs(tf - tr) > 0.12: s -= 0.1; why.append('front/rear track differ by %.2f m' % abs(tf - tr))
    return max(0.0, round(s, 2)), why


def apply_user_edits(wdir, car):
    """re-apply hand edits (dummy positions, damage) from work/cars/<id>/ onto a freshly converted car folder"""
    du = os.path.join(wdir, 'dummies_user.json')
    if os.path.exists(du):
        from fobgm import BGM
        bp = os.path.join(car, 'body.bgm'); bb = BGM.load(bp); ud = json.load(open(du))
        for o in bb.objects:
            if o.name1 in ud: o.matrix[12:15] = ud[o.name1]
        open(bp, 'wb').write(bb.dump())
    cu = os.path.join(wdir, 'crash_user.dat')
    if os.path.exists(cu):
        import crashio
        try:
            new, old = crashio.read(cu), crashio.read(os.path.join(car, 'crash.dat'))
            sig = lambda ms: [(m['name'], [len(s['rec']) for s in m['surfs']]) for m in ms]
            if sig(new) == sig(old):
                import shutil; shutil.copy(cu, os.path.join(car, 'crash.dat'))
        except Exception: pass


def preview(work, c, donor):
    """convert one car into its preview folder, fill confidence/status"""
    import runner, wheels
    from convert import PS
    d = os.path.join(work, 'cars', c['id']); car = os.path.join(d, 'car'); os.makedirs(d, exist_ok=True)
    args = ['--ps', c['path'], '--donor', donor, '--out', car]
    for k in PARAM_KEYS:
        if c.get('params', {}).get(k) is not None: args += ['--' + k.replace('_', '-'), '%.4f' % float(c['params'][k])]
    rc, out = runner.run_convert(args)
    if rc:
        c.update(status='error', confidence=0.0, reasons=['convert failed: ' + out.strip().splitlines()[-1][:200] if out.strip() else 'convert failed']); return c
    apply_user_edits(d, car)
    rep = json.load(open(os.path.join(car, 'conversion_report.json')))
    ps = PS(c['path'], '00', 'A'); bgm, info = wheels.build(ps, 1, 1)
    open(os.path.join(d, 'tire.bgm'), 'wb').write(bgm.dump())
    score, why = confidence(rep)
    if c.get('spec_guessed', True): why.append('spec (class, drive, power, mass...) is a default guess: set it in the studio')
    c.update(confidence=score, reasons=why, frame=rep.get('frame', {}), wheels=info['db'])
    if c.get('status') not in ('approved', 'rejected', 'exported'):
        c['status'] = 'auto_ok' if score >= 0.75 and not [w for w in why if 'check' in w] else 'review'
    elif c['status'] == 'exported': c['status'] = 'review'          # changed after export -> look again
    return c


def scan(inp, work, donor, only_new=True, log=print):
    m = load(work); m['donor'] = donor; have = {c['id']: c for c in m['cars']}
    for p in find_cars(inp):
        i = car_id(p)
        if i in have and only_new: continue
        c = have.get(i) or dict(id=i, path=p, name=i, params={}, spec=dict(DEFAULT_SPEC, **{'class': 'Professional'}), spec_guessed=True, slot=None)
        sp = os.path.join(p, 'spec.json')
        if os.path.exists(sp): c['spec'] = dict(DEFAULT_SPEC, **json.load(open(sp))); c['spec_guessed'] = False
        log('convert %s ...' % i); preview(work, c, donor); log('  %s conf %.2f %s' % (i, c['confidence'], c['status']))
        if i not in have: m['cars'].append(c)
        save(work, m)
    return m


def assign_slots(m, db_path):
    """free cars of the wanted class (in DB order) for approved cars without slot; never one slot twice"""
    from fo2db.fopdb import PDB
    db = PDB.load(db_path); taken = {c['slot'] for c in m['cars'] if c.get('slot')}
    for c in m['cars']:
        if c['status'] != 'approved' or c.get('slot'): continue
        cls = c['spec'].get('class', 'Professional')
        base = 'root/Data/Cars/' + cls
        for k in db.children(db.index(base)):
            path = db.path(k) if hasattr(db, 'path') else None
            if path and path not in taken: c['slot'] = path; taken.add(path); break
    return m


def export(work, db, out, log=print):
    import pipeline
    m = load(work); donor = m['donor']; reg = os.path.join(work, 'optics_reg'); os.makedirs(out, exist_ok=True)
    assign_slots(m, db); cur = db; done = []
    for c in m['cars']:
        if c['status'] != 'approved': continue
        sp = os.path.join(work, 'cars', c['id'], 'spec.json'); spec = dict(c['spec']); spec['name'] = c.get('name') or c['id']
        spec.setdefault('data_path', 'data/cars/car_%s/' % c['id'])
        json.dump(spec, open(sp, 'w'))
        a = ['--ps', c['path'], '--donor', donor, '--spec', sp, '--db', cur, '--reg', reg, '--out', out]
        if c.get('slot'): a += ['--replace', c['slot']]
        ca = ' '.join('--%s %.4f' % (k.replace('_', '-'), float(c['params'][k])) for k in PARAM_KEYS if c.get('params', {}).get(k) is not None)
        if ca: a += ['--convert-args', ca]
        old = sys.argv; sys.argv = ['pipeline'] + a; buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf): pipeline.main()
            from fo2db.fopdb import PDB
            _db = PDB.load(os.path.join(out, 'flatout2.db')); dp = spec['data_path']
            if c.get('slot'): dp = {v.name: v.get() for v in _db.nodes[_db.index(c['slot'])].values}['DataPath'].replace('\\', '/')
            apply_user_edits(os.path.join(work, 'cars', c['id']), os.path.join(out, dp))
            c['status'] = 'exported'; cur = os.path.join(out, 'flatout2.db'); done.append(c['id']); log('exported ' + c['id'] + (' -> ' + c['slot'] if c.get('slot') else ' (new car)'))
        except SystemExit as e:
            c['status'] = 'error'; c['reasons'] = ['export failed: ' + str(e)[:300]]; log('FAILED ' + c['id'])
        finally: sys.argv = old
        save(work, m)
    return done


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('scan'); s.add_argument('--in', dest='inp', required=True); s.add_argument('--work', required=True)
    s.add_argument('--donor', required=True); s.add_argument('--redo', action='store_true')
    e = sub.add_parser('export'); e.add_argument('--work', required=True); e.add_argument('--db', required=True); e.add_argument('--out', required=True)
    a = ap.parse_args()
    if a.cmd == 'scan':
        m = scan(a.inp, a.work, a.donor, only_new=not a.redo)
        for st in ('auto_ok', 'review', 'error'): print(st, [c['id'] for c in m['cars'] if c['status'] == st])
    else:
        print('exported:', export(a.work, a.db, a.out))


if __name__ == '__main__':
    main()
