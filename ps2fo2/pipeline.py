#!/usr/bin/env python3
"""One run: NFS car folder -> complete FlatOut 2 car (alpha).

  python3 pipeline.py --ps <NFS car dir> --donor <FO2 car dir> --spec car.json --db flatout2.db --reg <registry dir> --out <out dir>

Writes into <out>:
  <spec.data_path>/            body.bgm, crash.dat, *.ini, skins, misc textures        (convert.py)
  data/cars/shared/            tire_<MeshId>.bgm + tire_<SkinId>.dds (wheels), lights*.dds (optics atlas export)
  flatout2.db                  copy of the DB with the new car registered and tuned
  PIPELINE_REPORT.txt          everything that was decided, substituted or must be checked by hand
The optics registry (--reg) persists between runs, so cars added later never move earlier ones.
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def next_ids(db):
    from fo2db.fopdb import PDB
    mesh, skin = [], []
    for k in db.children(db.index('root/Data/Parts/Tires')):
        v = {x.name: x.get() for x in db.nodes[k].values}
        mesh.append(v.get('MeshId', 0)); skin.append(v.get('SkinId', 0))
    return max(mesh) + 1, max(skin) + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ps', required=True); ap.add_argument('--donor', required=True)
    ap.add_argument('--spec', required=True); ap.add_argument('--db', required=True)
    ap.add_argument('--reg', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--kit', default='00'); ap.add_argument('--lod', default='A')
    ap.add_argument('--ride-height', type=float, default=0.0)
    ap.add_argument('--optics-size', type=int, default=2048); ap.add_argument('--optics-scale', type=float, default=0.5)
    ap.add_argument('--convert-args', default='', help='extra arguments passed to convert.py (quoted)')
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    R = ['PIPELINE REPORT  car "%s"  class %s' % (spec['name'], spec['class']), 'NOT game-verified.', '']
    from convert import PS
    from fo2db.fopdb import PDB
    import wheels, optics, tuning
    from textures import write_dds_dxt3

    # 1. body and car folder -------------------------------------------------------------------------------
    car_dir = os.path.join(a.out, spec['data_path'])
    cmd = [sys.executable, '-I', os.path.join(HERE, 'convert.py'), '--ps', a.ps, '--donor', a.donor, '--out', car_dir,
           '--kit', a.kit, '--lod', a.lod, '--ride-height', str(a.ride_height)] + a.convert_args.split()
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: sys.exit('convert.py failed:\n' + r.stdout[-1500:] + r.stderr[-1500:])
    R.append('[1] body: ' + r.stdout.strip().splitlines()[-1])
    R.append('    see %s/CONVERSION_REPORT.txt for the per-part decisions' % spec['data_path'])

    # 2. wheels --------------------------------------------------------------------------------------------
    db = PDB.load(a.db)
    mesh_id, skin_id = next_ids(db)
    ps = PS(a.ps, a.kit, a.lod)
    shared = os.path.join(a.out, 'data', 'cars', 'shared'); os.makedirs(shared, exist_ok=True)
    bgm, winfo = wheels.build(ps, mesh_id, skin_id)
    open(os.path.join(shared, 'tire_%d.bgm' % mesh_id), 'wb').write(bgm.dump())
    write_dds_dxt3(wheels.tire_atlas(), os.path.join(shared, 'tire_%02d.dds' % skin_id))
    R.append('[2] wheels: tire_%d.bgm (MeshId %d), tire_%02d.dds (SkinId %d), radius %.3f width %.3f' %
             (mesh_id, mesh_id, skin_id, skin_id, winfo['radius'], winfo['width']))
    R.append('    CHECK: tire texture is a flat placeholder (generic NFS WHEEL/TIRE_STYLE textures are not available)')

    # 3. optics --------------------------------------------------------------------------------------------
    atl = optics.Atlas(a.reg, a.optics_size)
    orep = atl.add_car(ps.prefix, optics.nfs_textures(ps), a.optics_scale)
    atl.save(); atl.export(shared)
    json.dump(orep, open(os.path.join(a.reg, 'optics_%s.json' % ps.prefix), 'w'), indent=1)
    R.append('[3] optics: %d cells in the shared atlas (%d canvases), exported lights*.dds to data/cars/shared' %
             (len(orep['cells']), len(atl.reg['shelves']) or 1))
    R += ['    ' + n for n in orep['notes']]
    R.append('    CHECK: lights.ini Mapping values are stock defaults (meaning unconfirmed); atlas size must be accepted by the game')

    # 4. database ------------------------------------------------------------------------------------------
    info = tuning.register(db, spec, winfo['db'])
    open(os.path.join(a.out, 'flatout2.db'), 'wb').write(db.dump())
    R.append('[4] database: ' + tuning.format_report(info).replace('\n', '\n    '))
    R.append('    CHECK: engine/gearbox/suspension numbers are heuristics; tune after driving it')
    R += ['', 'MANUAL REVIEW LIST',
          ' - wheel position (axles, track, height): use --wheel-z, --track-front/rear, --ride-height, --front/rear-axle-x',
          ' - seats, door/hood/trunk joints and exhaust dummies are heuristic',
          ' - skins are flat colours; crash.dat is procedural; suspension/shocks come from the donor',
          ' - reverse lights / second headlights are skipped in lights.ini until the model has their dummies and materials']
    open(os.path.join(a.out, 'PIPELINE_REPORT.txt'), 'w').write('\n'.join(R) + '\n')
    print('\n'.join(R))


if __name__ == '__main__':
    main()
