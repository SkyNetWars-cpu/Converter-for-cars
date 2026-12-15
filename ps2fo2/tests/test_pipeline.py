"""python3 -I tests/test_pipeline.py <NFS car dir> <donor dir> <flatout2.db>   (runs the whole pipeline into a temp dir)"""
import os, subprocess, sys, tempfile
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ps, donor, db = sys.argv[1:4]; out = tempfile.mkdtemp(); reg = tempfile.mkdtemp()
r = subprocess.run([sys.executable, '-I', os.path.join(here, 'pipeline.py'), '--ps', ps, '--donor', donor, '--spec',
                    os.path.join(here, 'tests', 'r32_spec.json'), '--db', db, '--reg', reg, '--out', out], capture_output=True, text=True)
assert r.returncode == 0, r.stdout[-800:] + r.stderr[-800:]
for f in ('flatout2.db', 'PIPELINE_REPORT.txt', 'data/cars/car_46/body.bgm', 'data/cars/car_46/panels.ini', 'data/cars/car_46/lights.ini',
          'data/cars/shared/lights.dds', 'data/cars/shared/lights_damaged.dds', 'data/cars/shared/lights_glow.dds',
          'data/cars/shared/lights_glowlit.dds'):
    assert os.path.exists(os.path.join(out, f)), f
assert any(n.startswith('tire_') and n.endswith('.bgm') for n in os.listdir(os.path.join(out, 'data/cars/shared')))
print('OK pipeline')
