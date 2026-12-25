import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import queue, threading, time, unittest
from pathlib import Path
from hotkey_support import (parse_binding, validate_bindings, normalize_bindings, BindingError,
                            DEFAULT_BINDINGS, GlobalHotkeyListener)

class Config(unittest.TestCase):
    def test_legacy_defaults_migrate(self):
        self.assertEqual(normalize_bindings(None), DEFAULT_BINDINGS)
        self.assertEqual(sum(bool(v) for v in DEFAULT_BINDINGS.values()),8)
    def test_alias_and_order(self):
        self.assertEqual(parse_binding('shift+control+←'),('Ctrl+Shift+Left',6,37))
        self.assertEqual(parse_binding('Ctrl+Shift+Ё'),parse_binding('Ctrl+Shift+Grave'))
    def test_invalid_reserved_or_unmodified(self):
        for x in ('A','Shift+A','Ctrl+F12','Ctrl+Ctrl+A','Ctrl+','Ctrl+Ж','Ctrl+Alt+Shift+Win+F25',42):
            with self.subTest(x=x),self.assertRaises(BindingError):parse_binding(x)
    def test_duplicate_canonical(self):
        with self.assertRaises(BindingError):validate_bindings({'next':'shift+ctrl+←'})
    def test_disabled_action_and_bad_config(self):
        self.assertEqual(validate_bindings({'next':''})['next'],'')
        self.assertFalse(any(normalize_bindings({'next':'bad'}).values()))
    def test_source_sync(self):
        p=Path(__file__).resolve().parent.parent
        self.assertTrue((p/'nathud.pyw').is_file())

class FakeAPI:
    def __init__(self):self.active={};self.pending=queue.Queue();self.owner=None;self.calls=[];self.taken=[]
    def verify(self):
        ident=threading.get_ident()
        if self.owner is None:self.owner=ident
        assert ident==self.owner
    def register(self,ident,mods,key):
        self.verify();self.calls.append(('register',ident,mods,key))
        if key==ord('B'):return 1409
        self.active[ident]=(mods,key);return 0
    def unregister(self,ident):self.verify();self.calls.append(('unregister',ident));self.active.pop(ident,None)
    def take(self):
        self.verify()
        try:
            item=self.pending.get_nowait();self.taken.append(item);return item
        except queue.Empty:return None
    def get_id(self,vk):return next(i for i,(_,k) in self.active.items() if k==vk)

class Worker(unittest.TestCase):
    def setUp(self):
        self.apis=[];self.clock=[0]
        def factory():
            api=FakeAPI();self.apis.append(api);return api
        self.listener=GlobalHotkeyListener(api_factory=factory,clock=lambda:self.clock[0])
        self.addCleanup(self.clean)
    def clean(self):
        self.listener.stop();self.wait(lambda:self.listener.thread is None)
    def wait(self,check):
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            if check():return
            time.sleep(.005)
        self.fail('worker condition timeout')
    def start(self):
        self.listener.start();self.wait(lambda:self.listener.status()[1].get('next')=='ok');return self.apis[-1]
    def test_off_starts_no_native_worker(self):
        self.listener.configure({'next':'Ctrl+A'});self.assertFalse(self.apis);self.assertIsNone(self.listener.thread)
    def test_delivery_and_expiry(self):
        a=self.start();ident=a.get_id(39);a.pending.put(ident);self.wait(lambda:bool(self.listener._events));self.assertEqual(self.listener.drain(),['next']);a.pending.put(ident);self.wait(lambda:bool(self.listener._events));self.clock[0]=2;self.assertEqual(self.listener.drain(),[])
    def test_conflict_rebind_and_stale_message(self):
        a=self.start();old=a.get_id(39);self.listener.configure({'next':'Ctrl+B','prev':'Ctrl+A'});self.wait(lambda:self.listener.status()[1].get('next')=='error:1409')
        self.assertEqual(self.listener.status()[1]['prev'],'ok');self.assertNotIn(old,a.active)
        self.assertEqual(len(self.apis),1);a.pending.put(old);a.pending.put(a.get_id(65));self.wait(lambda:bool(self.listener._events));self.assertEqual(self.listener.drain(),['prev'])
    def test_invalid_change_leaves_previous_active(self):
        a=self.start();previous=dict(a.active)
        with self.assertRaises(BindingError):self.listener.configure({'next':'Ctrl+Shift+Left'})
        self.assertEqual(a.active,previous)
    def test_toggle_clears_queue_and_unregisters(self):
        a=self.start();a.pending.put(a.get_id(39));self.wait(lambda:bool(self.listener._events));self.listener.stop();self.assertEqual(self.listener.drain(),[])
        self.wait(lambda:self.listener.thread is None);self.assertFalse(a.active)
    def test_alternate_source_action(self):
        a=self.start();a.pending.put(a.get_id(192));self.wait(lambda:bool(self.listener._events));self.assertEqual(self.listener.drain(),['cycle_src'])
    def test_rapid_toggle_and_reconfigure(self):
        a=self.start()
        for _ in range(20):self.listener.stop();self.listener.start()
        self.listener.configure({'next':'Ctrl+A'});self.wait(lambda:self.listener.status()[1].get('next')=='ok' and any(k==65 for _,k in self.apis[-1].active.values()))
        self.assertTrue(all(not api.active for api in self.apis[:-1]))

if __name__=='__main__':unittest.main()
