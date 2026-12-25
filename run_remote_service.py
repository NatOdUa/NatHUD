"""Isolated DEV service only, loopback REST. Use private test token and allowlist.
Set NATHUD_REMOTE_REGISTRY_PATH to an existing private state directory/file to persist pairing.
"""
import os
from nathud_remote_server import NatHUDServer
from nathud_remote_bot import NatHUDRemoteBotApp

def main():
    token=os.environ.get('NATHUD_REMOTE_TEST_TOKEN','').strip()
    users={int(x.strip()) for x in os.environ.get('NATHUD_REMOTE_TEST_USERS','').split(',') if x.strip()}
    if not token or not users:raise SystemExit('Separate test token and nonempty owner allowlist required')
    registry_path=os.environ.get('NATHUD_REMOTE_REGISTRY_PATH','').strip()
    broker=None
    if registry_path:
        from persistent_registry import PersistentBroker
        broker=PersistentBroker(registry_path)
    server=NatHUDServer(port=int(os.environ.get('NATHUD_REMOTE_PORT','5055')),broker=broker)
    app=NatHUDRemoteBotApp(token, server.broker, server.pairing, users, max_volume=80).build_application()
    server.start()
    try:app.run_polling(drop_pending_updates=True)
    finally:
        server.stop()
        if broker is not None:broker.close()

if __name__=='__main__':main()
