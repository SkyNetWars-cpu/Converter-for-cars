#!/usr/bin/env python3
"""Local server for the 3D studio (no internet needed: three.js is bundled in vendor/).

  python3 studio/server.py --work <batch work dir> [--donor ..] [--db flatout2.db] [--out ..]   (batch mode)
  python3 studio/server.py --car <converted FO2 car folder> [--wheels <tire_N.bgm>] [--ps <NFS car dir> --donor <FO2 donor car dir>] [--port 8765]

--ps/--donor enable the 'Apply wheel positions' button: the car is re-converted with the slider values.
"""
import argparse, io, json, mimetypes, os, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, ROOT)
try:
    from studio import scene_export
except ImportError:
    import scene_export

CFG = {}
BATCH = {}
LOCK = threading.Lock()


def scene_json():
    sc = scene_export.export(CFG['car'], CFG.get('wheels')); sc['driver'] = get_driver(sc['objects']); return json.dumps(sc).encode()


def tex_png(name):
    from PIL import Image
    p = os.path.join(CFG['car'], os.path.basename(name))
    if not os.path.exists(p): return None
    im = Image.open(p).convert('RGBA'); buf = io.BytesIO(); im.save(buf, 'PNG'); return buf.getvalue()


def cur_car():
    return next((c for c in BATCH['m']['cars'] if c['id'] == BATCH.get('cur')), None)


def select(cid):
    import batch
    c = next((c for c in BATCH['m']['cars'] if c['id'] == cid), None)
    if not c: return False
    d = os.path.join(BATCH['work'], 'cars', cid)
    BATCH['cur'] = cid; CFG.update(car=os.path.join(d, 'car'), wheels=os.path.join(d, 'tire.bgm'), ps=c['path'], donor=BATCH['m']['donor'])
    return True


def user_dir():
    return os.path.join(BATCH['work'], 'cars', BATCH['cur']) if BATCH else CFG['car']


def default_driver(objs):
    # hip point: x/y like the stock cars, z at 37 % of the wheelbase (measured on FO2 car_1 DB DriverLoc and its axles)
    try:
        zr = objs['placeholder_tire_rl'][2]; zf = objs['placeholder_tire_fl'][2]
        return [-0.34, 0.28, round(zr + 0.373 * (zf - zr), 3)]
    except Exception: return [-0.34, 0.28, -0.2]


def get_driver(objs):
    if BATCH:
        c = cur_car()
        if c and c['spec'].get('driver_loc'): return c['spec']['driver_loc']
    else:
        p = os.path.join(CFG['car'], 'driver.json')
        if os.path.exists(p): return json.load(open(p))
    return default_driver(objs)


def set_driver(loc):
    loc = [round(float(x), 3) for x in loc]
    if BATCH:
        import batch
        c = cur_car(); c['spec']['driver_loc'] = loc; batch.save(BATCH['work'], BATCH['m'])
    else: json.dump(loc, open(os.path.join(CFG['car'], 'driver.json'), 'w'))


def objects_set(data):
    from fobgm import BGM
    p = os.path.join(CFG['car'], 'body.bgm'); b = BGM.load(p)
    for o in b.objects:
        if o.name1 in data: o.matrix[12:15] = [float(x) for x in data[o.name1]]
    open(p, 'wb').write(b.dump())
    up = os.path.join(user_dir(), 'dummies_user.json'); cur = json.load(open(up)) if os.path.exists(up) else {}
    cur.update({k: [float(x) for x in v] for k, v in data.items()}); json.dump(cur, open(up, 'w'))


def crash_get():
    import crashio, numpy as np, base64
    from fobgm import BGM
    cd = crashio.read(os.path.join(CFG['car'], 'crash.dat')); b = BGM.load(os.path.join(CFG['car'], 'body.bgm'))
    names = [m.name for m in b.models]; out = {}
    for m in cd:
        if m['name'] not in names: continue
        mi = names.index(m['name']); piv = np.array(b.meshes[mi].matrix[12:15], dtype=np.float32)
        out[m['name']] = [dict(orig=base64.b64encode((s['rec'][:, 0:3] + piv).astype('<f4').tobytes()).decode(),
                               crash=base64.b64encode((s['rec'][:, 3:6] + piv).astype('<f4').tobytes()).decode()) for s in m['surfs']]
    return out


def crash_set(data):
    import crashio, numpy as np, base64
    from fobgm import BGM
    p = os.path.join(CFG['car'], 'crash.dat'); cd = crashio.read(p); b = BGM.load(os.path.join(CFG['car'], 'body.bgm'))
    names = [m.name for m in b.models]
    for m in cd:
        if m['name'] not in data: continue
        piv = np.array(b.meshes[names.index(m['name'])].matrix[12:15], dtype=np.float32)
        for s, new in zip(m['surfs'], data[m['name']]):
            a = np.frombuffer(base64.b64decode(new), '<f4').reshape(-1, 3)
            if len(a) == len(s['rec']): s['rec'][:, 3:6] = a - piv
    crashio.write(cd, p)
    if BATCH:                                   # remember the hand-made damage so a re-convert can re-apply it
        import shutil; shutil.copy(p, os.path.join(BATCH['work'], 'cars', BATCH['cur'], 'crash_user.dat'))


def reconvert(params):
    if BATCH:
        import batch
        c = cur_car()
        if not c: return False, 'no car selected'
        c.setdefault('params', {}).update({k: v for k, v in params.items() if v is not None})
        batch.preview(BATCH['work'], c, BATCH['m']['donor']); batch.save(BATCH['work'], BATCH['m'])
        return c['status'] != 'error', '; '.join(c.get('reasons', []))
    if not (CFG.get('ps') and CFG.get('donor')): return False, 'server started without --ps/--donor'
    args = ['--ps', CFG['ps'], '--donor', CFG['donor'], '--out', CFG['car']]
    for k in ('front_axle_x', 'rear_axle_x', 'track_front', 'track_rear', 'wheel_z', 'ride_height'):
        if params.get(k) is not None: args += ['--' + k.replace('_', '-'), '%.4f' % float(params[k])]
    import runner
    rc, out = runner.run_convert(args)
    return rc == 0, out[-1500:]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype):
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path); p = unquote(u.path)
        if p == '/api/cars':
            return self.send(200, json.dumps(dict(cur=BATCH.get('cur'), cars=BATCH['m']['cars'] if BATCH else [], batch=bool(BATCH))).encode(), 'application/json')
        if p == '/api/crash':
            with LOCK: return self.send(200, json.dumps(crash_get()).encode(), 'application/json')
        if p == '/api/scene':
            if not CFG.get('car'): return self.send(200, b'{"models":[],"materials":[],"textures":[]}', 'application/json')
            with LOCK: return self.send(200, scene_json(), 'application/json')
        if p.startswith('/tex/'):
            b = tex_png(p[5:])
            return self.send(200, b, 'image/png') if b else self.send(404, b'no texture', 'text/plain')
        rel = 'web/index.html' if p == '/' else p.lstrip('/')
        f = os.path.normpath(os.path.join(HERE, rel))
        if not f.startswith(HERE) or not os.path.isfile(f): return self.send(404, b'not found', 'text/plain')
        ct = 'text/javascript' if f.endswith('.js') else (mimetypes.guess_type(f)[0] or 'application/octet-stream')
        self.send(200, open(f, 'rb').read(), ct)

    def do_POST(self):
        if self.path == '/api/reconvert':
            n = int(self.headers.get('Content-Length', 0)); params = json.loads(self.rfile.read(n) or b'{}')
            with LOCK:
                ok, log = reconvert(params)
                return self.send(200, json.dumps(dict(ok=ok, log=log)).encode(), 'application/json')
        n = int(self.headers.get('Content-Length', 0)); b = json.loads(self.rfile.read(n) or b'{}') if n else {}
        if self.path == '/api/objects':
            with LOCK: objects_set(b); return self.send(200, b'{"ok":true}', 'application/json')
        if self.path == '/api/driver':
            with LOCK: set_driver(b['loc']); return self.send(200, b'{"ok":true}', 'application/json')
        if self.path == '/api/crash':
            with LOCK: crash_set(b); return self.send(200, b'{"ok":true}', 'application/json')
        if BATCH and self.path == '/api/select':
            with LOCK: return self.send(200, json.dumps(dict(ok=select(b.get('id')))).encode(), 'application/json')
        if BATCH and self.path == '/api/set':                       # status / name / spec / slot of one car
            import batch
            with LOCK:
                c = next((c for c in BATCH['m']['cars'] if c['id'] == b.get('id')), None)
                if not c: return self.send(200, b'{"ok":false}', 'application/json')
                for k in ('status', 'name', 'slot'):
                    if k in b: c[k] = b[k]
                if 'spec' in b: c['spec'].update(b['spec']); c['spec_guessed'] = False
                batch.save(BATCH['work'], BATCH['m']); return self.send(200, b'{"ok":true}', 'application/json')
        if BATCH and self.path == '/api/scan':
            import batch
            with LOCK:
                try: BATCH['m'] = batch.scan(b['in'], BATCH['work'], BATCH['m']['donor'], log=lambda s: None); ok, msg = True, 'ok'
                except Exception as e: ok, msg = False, str(e)
                return self.send(200, json.dumps(dict(ok=ok, log=msg)).encode(), 'application/json')
        if BATCH and self.path == '/api/export':
            import batch
            with LOCK:
                lines = []
                try:
                    batch.save(BATCH['work'], BATCH['m']); done = batch.export(BATCH['work'], b.get('db') or BATCH['db'], b.get('out') or BATCH['out'], log=lines.append)
                    BATCH['m'] = batch.load(BATCH['work']); ok = True
                except Exception as e: ok = False; lines.append('%s: %s' % (type(e).__name__, e))
                return self.send(200, json.dumps(dict(ok=ok, log='\n'.join(lines))).encode(), 'application/json')
        self.send(404, b'not found', 'text/plain')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--car'); ap.add_argument('--work'); ap.add_argument('--db'); ap.add_argument('--out'); ap.add_argument('--wheels'); ap.add_argument('--ps'); ap.add_argument('--donor')
    ap.add_argument('--port', type=int, default=8765); ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args(); CFG.update(car=a.car, wheels=a.wheels, ps=a.ps, donor=a.donor)
    if a.work:
        import batch
        BATCH.update(work=a.work, m=batch.load(a.work), db=a.db or '', out=a.out or os.path.join(a.work, 'export'))
        if a.donor: BATCH['m']['donor'] = a.donor
        if BATCH['m']['cars']: select(BATCH['m']['cars'][0]['id'])
    elif not a.car: ap.error('give --car or --work')
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), H)
    url = 'http://127.0.0.1:%d/' % a.port; print('Studio:', url)
    if not a.no_browser:
        import webbrowser; threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass


if __name__ == '__main__':
    main()
