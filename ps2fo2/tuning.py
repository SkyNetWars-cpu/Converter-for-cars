#!/usr/bin/env python3
"""Real-prototype data -> flatout2.db parameters ("was -> became" report).

A car spec (JSON) describes the REAL prototype:
  {"name":"R32","class":"Professional","data_path":"data/cars/car_46/","drive":"AWD","gears":6,
   "hp":250,"torque_nm":320,"redline_rpm":7000,"peak_power_rpm":6300,"mass_kg":1500,"vmax_kmh":250,
   "price":42000,"sport":0.10}
`sport` makes the car sportier/more aggressive than the prototype (power, anti-roll, damping, brakes).
Real power is mapped into the power band of the target class that already exists in the DB, so a
Derby car never gets Street-class power (and vice-versa). All numbers are heuristics, not game-verified.
"""
import json, math, sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fo2db.fopdb import PDB
from fo2db.cars import add_car, replace_car, PART_KINDS

DRIVE = {'FWD': (True, False, 216, 216), 'RWD': (False, True, 217, 217), 'AWD': (True, True, 216, 217)}
# real hp range expected for each class (used to place a prototype inside the class band)
REAL_HP = {'Beginner': (70, 230), 'Amateur': (110, 330), 'Professional': (200, 650), 'Bonus': (100, 500), 'Stunt': (100, 500)}
FIRST_GEAR = {4: 3.6, 5: 3.6, 6: 3.55, 7: 3.5}
TOP_GEAR = {4: 0.95, 5: 0.80, 6: 0.74, 7: 0.70}


def vals(db, i): return {v.name: v.get() for v in db.nodes[i].values}


def class_band(db, cls):
    """min/max of PeakPower and PeakTorque (stock value) over the cars of a class."""
    p, t = [], []
    for k in db.children(db.index('root/Data/Cars/' + cls)):
        e = vals(db, db.nodes[k].find('Engine').get())
        p.append(e['PeakPower'][0]); t.append(e['PeakTorque'][0])
    return (min(p), max(p)), (min(t), max(t))


def pick_template(db, cls, drive, mass):
    """closest car (by mass) of the class with the requested drive layout, else any class."""
    want = DRIVE[drive]
    best = None
    for pass_cls in (cls, None):
        for c in db.children(db.index('root/Data/Cars')):
            if pass_cls and db.nodes[c].name != pass_cls: continue
            for k in db.children(c):
                n = db.nodes[k]; b = vals(db, n.find('Body').get())
                if (b['FrontTraction'], b['RearTraction'], b['FrontDifferential'], b['RearDifferential']) != want: continue
                m = n.find('Mass').get()[0] if n.find('Mass') else 1500
                d = abs(m - mass)
                if best is None or d < best[0]: best = (d, db.path(k))
        if best: return best[1]
    raise ValueError('no template for drive ' + drive)


def gear_table(n, first, top):
    return [first * (top / first) ** (i / (n - 1)) for i in range(n)]


def tune(db, spec, tire=None, replace=None):
    """-> dict(template, class, overrides, price, mass, report[list of (section, key, was, now)])"""
    cls = spec['class']; sport = spec.get('sport', 0.10)
    n = int(spec.get('gears', 5)); mass = float(spec['mass_kg'])
    tpl = replace or pick_template(db, cls, spec['drive'], mass)
    ti = db.index(tpl); tn = db.nodes[ti]
    old = {k: vals(db, tn.find(k).get()) for k in PART_KINDS}; old['Car'] = vals(db, ti)
    (plo, phi), (qlo, qhi) = class_band(db, cls)
    rlo, rhi = REAL_HP[cls]
    t = min(1.0, max(0.0, (spec['hp'] - rlo) / (rhi - rlo)))
    hp = (plo + t * (phi - plo)) * (1 + sport)
    k = hp / spec['hp']
    tq = min(qhi * 1.15, max(qlo * 0.9, spec['torque_nm'] * k))
    red = float(spec.get('redline_rpm', 7000)); pk = float(spec.get('peak_power_rpm', red * 0.9))
    r = (tire or {}).get('FrontRadius') or old['Tires']['FrontRadius']
    top = TOP_GEAR[min(max(n, 4), 7)]; first = FIRST_GEAR[min(max(n, 4), 7)]
    vmax = min(float(spec.get('vmax_kmh', 220)), 330)
    end = (red * 2 * math.pi / 60 * r) / (vmax / 3.6 * top)
    end = min(5.8, max(3.0, end))
    gr = gear_table(n, first, top)
    g = old['Gearbox']
    gear_ov = {'NumGears': n, 'EndRatio': [round(end, 3)] * 2}
    for i in range(1, 7):
        base = g['Gear%d' % i]
        if i <= n: gear_ov['Gear%d' % i] = [round(gr[i - 1], 3), base[1] or 0.1, round(gr[i - 1], 3), base[3] or 0.1]
        else: gear_ov['Gear%d' % i] = [0.0, 0.0, 0.0, 0.0]
    dr = DRIVE[spec['drive']]
    sc = lambda pair, f: [round(x * f, 4) for x in pair]
    s = old['Suspension']
    ov = {
        'Engine': {'PeakPower': [round(hp, 1), round(hp * 1.10, 1)], 'PeakPowerRpm': [pk, round(pk * 1.07)],
                   'PeakTorque': [round(tq, 1), round(tq * 1.10, 1)], 'PeakTorqueRpm': [round(pk * 0.78), round(pk * 0.83)],
                   'RedLineRpm': [red, round(red * 1.07)]},
        'Gearbox': gear_ov,
        'Body': {'FrontTraction': dr[0], 'RearTraction': dr[1], 'FrontDifferential': dr[2], 'RearDifferential': dr[3],
                 'BrakeTorque': sc(old['Body']['BrakeTorque'], (mass / (tn.find('Mass').get()[0])) * (1 + sport * 0.5))},
        'Suspension': {key: sc(s[key], 1 + sport * f) for key, f in
                       (('FrontRollbarStiffness', 1.5), ('RearRollbarStiffness', 1.5), ('FrontBumpDamp', 1.0), ('FrontReboundDamp', 1.0),
                        ('RearBumpDamp', 1.0), ('RearReboundDamp', 1.0))},
    }
    if tire:
        ov['Tires'] = {kk: tire[kk] for kk in ('MeshId', 'SkinId', 'FrontRadius', 'RearRadius', 'FrontWidth', 'RearWidth') if kk in tire}
    if spec.get('driver_loc'): ov.setdefault('Car', {})['DriverLoc'] = [round(float(x), 3) for x in spec['driver_loc']]
    report = []
    for sec, d in ov.items():
        for key, new in d.items():
            was = old[sec].get(key)
            if was != new: report.append((sec, key, was, new))
    return dict(template=tpl, cls=cls, overrides=ov, price=spec.get('price'), mass=[round(mass), round(mass * 1.10)], report=report)


def register(db, spec, tire=None, replace=None):
    """replace='root/Data/Cars/<Class>/CarNN' re-uses that slot (same DataPath, no car-limit issue); otherwise a new car is added."""
    t = tune(db, spec, tire, replace)
    if replace:
        info = replace_car(db, replace, spec['name'], t['price'], t['mass'], t['overrides'], (t['overrides'] or {}).get('Tires'))
        info['report'] = t['report']; info['template'] = replace
        return info
    info = add_car(db, t['template'], t['cls'], spec['name'], spec['data_path'], price=t['price'], mass=t['mass'],
                   overrides=t['overrides'])
    info['report'] = t['report']; info['template'] = t['template']
    return info


def format_report(info):
    L = ['Car %s (%s) cloned from %s' % (info['car'], info['parts'], info['template']), 'section.key: was -> now']
    for sec, key, was, now in info['report']: L.append('  %s.%s: %s -> %s' % (sec, key, was, now))
    return '\n'.join(L)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', required=True); ap.add_argument('--spec', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--wheels', help='wheels_<N>.json written by wheels.py')
    a = ap.parse_args()
    db = PDB.load(a.db); spec = json.load(open(a.spec))
    tire = json.load(open(a.wheels))['db'] if a.wheels else None
    info = register(db, spec, tire)
    open(a.out, 'wb').write(db.dump())
    print(format_report(info))


if __name__ == '__main__':
    main()
