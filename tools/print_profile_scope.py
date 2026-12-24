"""Obtain the exact namespace for opt-in DEV host registration."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from profile_scope import profile_scope
if len(sys.argv)!=3:raise SystemExit("usage: print_profile_scope.py PROFILE_CONFIG HUD_EXE_OR_SCRIPT")
print(profile_scope(sys.argv[1],sys.argv[2]))
