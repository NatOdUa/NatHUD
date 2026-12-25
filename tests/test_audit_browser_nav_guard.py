"""Independent edge regression: local no-receipt browser navigation must not run in protocol 1."""
import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import time
import unittest
import browser_bridge


def state(protocol=2):
    return dict(session='doc1', track='video1', title='Song', playing=True,
                muted=False, volume=50, position=5, duration=120,
                actions=['play', 'pause', 'next', 'prev'], protocol=protocol,
                seeking=False)


class BrowserLocalNavSafety(unittest.TestCase):
    def test_stale_page_must_not_queue_local_next(self):
        m = browser_bridge.Mailbox()
        m.exchange({'state':state(1)})
        for action in ('next','prev'):
            self.assertFalse(m.submit('id'+action,1,action,{},'doc1',time.monotonic()+2,
                                      expected_track='video1',guard=None))
        self.assertIsNone(m.exchange({'state':state(1)}))

    def test_stable_page_allows_local_navigation(self):
        m=browser_bridge.Mailbox()
        m.exchange({'state':state(2)})
        self.assertTrue(m.submit('id',1,'next',{},'doc1',time.monotonic()+2,
                                 expected_track='video1',guard=None))
        self.assertEqual(m.exchange({'state':state(2)})['action'],'next')

    def test_transition_receipt_still_requires_guard_and_protocol(self):
        m=browser_bridge.Mailbox()
        m.exchange({'state':state(1)})
        self.assertFalse(m.submit_transition('id',1,'next','doc1','video1',time.monotonic()+2,lambda:True))
        m.exchange({'state':state(2)})
        self.assertTrue(m.submit_transition('id',1,'next','doc1','video1',time.monotonic()+2,lambda:True))

if __name__=='__main__': unittest.main()
