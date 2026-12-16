#!/usr/bin/env python3
"""Vehicle Studio launcher (this file is the entry point of the Windows .exe).

  vs studio   --car <car folder> [--wheels tire_N.bgm] [--ps <NFS car dir> --donor <FO2 car dir>]   3D studio in the browser
  vs pipeline --ps ... --donor ... --spec car.json --db flatout2.db --reg <dir> --out <dir> [--replace root/Data/Cars/Class/CarNN]
  vs batch    scan --in <folder> --work <dir> --donor <car>  |  export --work <dir> --db flatout2.db --out <dir>
  vs convert  --ps ... --donor ... --out ...            body only
  vs wheels   --ps ... --out ... --mesh-id N --skin-id M
  vs optics   --ps ... --reg ...
  vs tuning   --db ... --spec ... --out ...
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import convert, pipeline, wheels, optics, tuning, batch            # noqa  (explicit imports so the exe bundles them)
from studio import server

CMDS = {'studio': server.main, 'pipeline': pipeline.main, 'convert': convert.main, 'wheels': wheels.main,
        'optics': optics.main, 'batch': batch.main, 'tuning': tuning.main}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS:
        print(__doc__)
        if getattr(sys, 'frozen', False): input('Enter to close ')
        return
    cmd = sys.argv[1]; sys.argv = ['vs ' + cmd] + sys.argv[2:]
    CMDS[cmd]()


if __name__ == '__main__':
    main()
