"""Run source checks without compiling an executable, installing or publishing.
Usage: python tools/check_recovery_source.py [--require-all]
"""
import argparse
from pathlib import Path
import subprocess
import sys
import unittest
import os


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--require-all',action='store_true',help='treat skipped Python tests as failures')
    args=ap.parse_args()
    root=Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0,str(root))
    os.environ.setdefault('PYTHONDONTWRITEBYTECODE','1')
    sys.dont_write_bytecode=True
    paths=[p for p in root.rglob('*') if p.suffix in ('.py','.pyw') and not
           set(p.relative_to(root).parts)&{'.git','build','dist','Output','.venv','__pycache__'}]
    for p in paths:compile(p.read_bytes(),str(p),'exec')
    print('SOURCE SYNTAX:',len(paths),'files PASS',flush=True)
    suite=unittest.defaultTestLoader.discover(str(root/'tests'),pattern='test_*.py')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    good=result.wasSuccessful() and (not args.require_all or not result.skipped)
    for p in sorted((root/'browser_extension').glob('test*.cjs')):
        print('===',p.name,'===',flush=True)
        good=(subprocess.run(['node',str(p)],cwd=p.parent).returncode==0) and good
    if os.name=='nt' and args.require_all:
        good=(subprocess.run([sys.executable,str(root/'tools/check_r4_qt_views.py')]).returncode==0) and good
        good=(subprocess.run([sys.executable,str(root/'tools/check_r8_qt_layouts.py')]).returncode==0) and good
    print('SOURCE_GATE:', 'PASS' if good else 'FAIL', '(no EXE built)')
    return 0 if good else 1

if __name__=='__main__':raise SystemExit(main())
