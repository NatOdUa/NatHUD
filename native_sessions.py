"""One-shot native pairing grants and revocable, origin/epoch-bound sessions.
Called under the mailbox lock. Monotonic TTL; no tokens serialized to disk/logs.
"""
import re
import secrets

ORIGIN = re.compile(r'chrome-extension://[a-p]{32}/?', re.ASCII)
EPOCH = re.compile(r'[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}', re.ASCII)
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}', re.ASCII)
GRANT_TTL = 45
SESSION_TTL = 24 * 3600

def canonical_origin(origin):
    return origin.rstrip('/') if isinstance(origin,str) and ORIGIN.fullmatch(origin) else None

def valid_epoch(epoch):
    return isinstance(epoch,str) and EPOCH.fullmatch(epoch) is not None

def valid_token(token):
    return isinstance(token,str) and TOKEN.fullmatch(token) is not None

def token_matches(left,right):
    return valid_token(left) and valid_token(right) and secrets.compare_digest(left,right)

class NativeSessions:
    def __init__(self,clock):
        self.clock=clock
        self.grant=None
        self.active=None

    def issue(self,origin=None):
        if origin is not None and not canonical_origin(origin):raise ValueError('invalid grant origin')
        token=secrets.token_urlsafe(32)
        self.grant=(token,self.clock()+GRANT_TTL,canonical_origin(origin))
        return token

    def redeem(self,grant,origin,epoch):
        origin=canonical_origin(origin)
        if not origin or not valid_epoch(epoch) or not self.grant:
            return None
        expected,expires,bound_origin=self.grant
        if (bound_origin is not None and origin!=bound_origin) or self.clock()>=expires or not token_matches(grant,expected):
            return None
        self.grant=None
        token=secrets.token_urlsafe(32)
        self.active=(token,origin,epoch,self.clock()+SESSION_TTL)
        return token

    def expire(self):
        """Report lease expiry to the mailbox so it can invalidate queued commands."""
        if self.active is not None and self.clock() >= self.active[3]:
            self.active=None
            return True
        return False

    def authorized(self,token,origin,session):
        # The mailbox owns lease cleanup. Do not erase expiry evidence here.
        if not self.active or not isinstance(session,str):return False
        expected,bound_origin,epoch,expires=self.active
        if self.clock()>=expires:return False
        return (token_matches(token,expected) and canonical_origin(origin)==bound_origin
                and session.startswith(epoch+':') and len(session)>len(epoch)+1)

    def revoke(self):
        self.active=None
        self.grant=None
