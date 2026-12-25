"""Explicit local-agent setup of the bundled Native Messaging host.

Run with --status (default) first. --enable/--disable affect only a verified
same-installation, same-profile registration. No browser profile editing.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_registration import registration_for, RegistrationError, EXTENSION_ID
from profile_scope import profile_scope


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--hud-exe',type=Path,required=True)
    p.add_argument('--profile-config',type=Path,required=True)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--status',action='store_true')
    mode.add_argument('--enable',action='store_true')
    mode.add_argument('--disable',action='store_true')
    a=p.parse_args()
    exe=a.hud_exe.resolve();profile=a.profile_config.resolve()
    if exe.suffix.casefold()!='.exe' or not exe.is_file() or not profile.is_file():
        p.error('Specify the exact existing HUD executable and profile config')
    try:
        reg=registration_for(exe.parent/'nathud-nmh.exe',profile_scope(profile,exe))
        if reg is None:
            print('BROWSER_HOST: Windows only');return 2
        if a.enable:reg.enable()
        if a.disable:reg.disable()
        state=reg.status()
        print('BROWSER_HOST:',state,'EXTENSION_ID:',EXTENSION_ID)
        return 0 if (not a.enable or state=='ready') and state!='conflict' else 2
    except (OSError, ValueError, RegistrationError):
        # Keep credential targets, user paths and exception text out of logs.
        print('BROWSER_HOST: failed or conflicting registration; no foreign registration was replaced')
        return 2


if __name__=='__main__':raise SystemExit(main())
