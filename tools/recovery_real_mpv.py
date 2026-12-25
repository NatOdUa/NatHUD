"""Windows-only acceptance with private silent WAVs and a dedicated MPV pipe.
Run from source: python tools/recovery_real_mpv.py --mpv C:\\path\\to\\mpv.exe
Does not open or alter existing players, profiles or the media library.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
import wave


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mpv',type=Path,required=True)
    args=parser.parse_args()
    if os.name!='nt':parser.error('Actual Windows named-pipe check requires Windows')
    mpv_exe=args.mpv.resolve(strict=True)
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root))
    from local_transport import mpv_operation, probe_mpv_navigation
    from mpv_client import MpvClient
    with tempfile.TemporaryDirectory(prefix='nathud-recovery-') as tmp:
        d=Path(tmp)
        files=[d/'A.wav',d/'B.wav']
        for file in files:
            with wave.open(str(file),'wb') as wav:
                wav.setparams((1,2,8000,0,'NONE','not compressed'))
                wav.writeframes(b'\0\0'*(8000*60))
        pipe=r'\\.\pipe\mpvserver-nathud-recovery-'+uuid.uuid4().hex
        proc=subprocess.Popen([str(mpv_exe),'--no-config','--load-scripts=no','--no-video','--ao=null','--idle=yes','--pause=yes','--input-ipc-server='+pipe,*map(str,files)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            client=MpvClient(pipe)
            def poll(pred,timeout=8):
                end=time.monotonic()+timeout
                while time.monotonic()<end and proc.poll() is None:
                    value=pred()
                    if value:return value
                    time.sleep(.05)
                raise RuntimeError('Timed out waiting for private MPV fixture')
            def snapshot():
                s=client.read_snapshot()
                return s if s.get('path') and s.get('duration') else None
            def target():
                state=poll(snapshot)
                return client.for_stamp(state['_pipe_server_stamp']),(pipe,state['path'])
            def check(kind,value):
                bound,t=target();start=time.monotonic();status,result=mpv_operation(lambda:proc.poll() is None,bound,t,kind,value)
                print(f'{kind} {value}: {status}, {(time.monotonic()-start)*1000:.1f} ms')
                if status!='acknowledged':raise AssertionError(kind+' not confirmed')
            print('READ_ONLY_BATCH: PASS' if poll(snapshot) else 'READ_ONLY_BATCH: FAIL')
            check('seek',40);check('seek',5);check('volume',37);check('volume_delta',5);check('mute_set',True);check('mute_set',False)
            for direction,expected in [('next','B.wav'),('prev','A.wav')]:
                bound,t=target();start=time.monotonic();status,result=probe_mpv_navigation(lambda:proc.poll() is None,bound,t,direction,settle=3.)
                print(f'{direction}: {status}, {(time.monotonic()-start)*1000:.1f} ms')
                if status!='acknowledged' or Path(result['path']).name!=expected:raise AssertionError('Incorrect navigation')
            print('PRIVATE_MPV_WINDOWS_E2E: PASS')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)

if __name__=='__main__':main()
