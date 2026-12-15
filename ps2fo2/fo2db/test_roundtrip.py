import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from fo2db.fopdb import PDB
a = open(sys.argv[1], 'rb').read(); b = PDB.load(sys.argv[1]).dump()
print('IDENTICAL' if a == b else 'DIFFERENT', len(a), len(b)); sys.exit(a != b)
