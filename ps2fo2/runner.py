"""Run convert.py either as a subprocess (normal Python) or in-process (frozen .exe, where there is no python to call)."""
import contextlib, io, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run_convert(args):
    """-> (returncode, output text)"""
    if getattr(sys, 'frozen', False):
        import convert
        buf = io.StringIO(); old = sys.argv; sys.argv = ['convert.py'] + list(args); code = 0
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                convert.main()
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (1 if e.code else 0)
            if isinstance(e.code, str): buf.write(e.code)
        except Exception as e:                                  # noqa
            code = 1; buf.write('%s: %s' % (type(e).__name__, e))
        finally: sys.argv = old
        return code, buf.getvalue()
    r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'convert.py')] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
