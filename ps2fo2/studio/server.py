#!/usr/bin/env python3
"""Local server for the 3D studio (no internet needed: three.js is bundled in vendor/).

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
LOCK = threading.Lock()


def scene_json():
    return json.dumps(scene_export.export(CFG['car'], CFG.get('wheels'))).encode()


def tex_png(name):
    from PIL import Image
    p = os.path.join(CFG['car'], os.path.basename(name))
    if not os.path.exists(p): return None
    im = Image.open(p).convert('RGBA'); buf = io.BytesIO(); im.save(buf, 'PNG'); return buf.getvalue()


def reconvert(params):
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
        if p == '/api/scene':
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
        self.send(404, b'not found', 'text/plain')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--car', required=True); ap.add_argument('--wheels'); ap.add_argument('--ps'); ap.add_argument('--donor')
    ap.add_argument('--port', type=int, default=8765); ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args(); CFG.update(car=a.car, wheels=a.wheels, ps=a.ps, donor=a.donor)
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), H)
    url = 'http://127.0.0.1:%d/' % a.port; print('Studio:', url)
    if not a.no_browser:
        import webbrowser; threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass


if __name__ == '__main__':
    main()
