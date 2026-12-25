"""Pure geometry and wired-HUD contract tests; no claim of live Windows UIA."""
from pathlib import Path
import ast
import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
from taskbar_widget import Bar, Element, occupancy, logical_slot, SlotPolicy, win11_supported, select_bar
from config_support import migrate_config
from desktop_mode import WindowsDesktop

BAR=Bar(11,22,r'\\.\DISPLAY2',(-2560,1392,2560,48),(-2560,0,2560,1440))

def tree(extra=(), tray=True, apps=True, root_rect=BAR.rect):
    nodes=[]
    if apps:
        nodes.append(Element((-1640,1392,660,48),50033,'TaskList',
                             children=(Element((-1640,1392,660,48),50000),)))
    if tray:
        nodes.append(Element((-300,1392,300,48),50033,'SystemTrayFrame',
                             children=(Element((-300,1392,300,48),50000),)))
    return Element(root_rect,50032,children=tuple(nodes)+extra)

class Occupancy(unittest.TestCase):
    def test_real_topology_and_full_unknown_leaf(self):
        blocks=occupancy(BAR.rect,tree())
        self.assertEqual(blocks,((-1640,1392,660,48),(-300,1392,300,48)))
        full=Element(BAR.rect,50025)
        blocks=occupancy(BAR.rect,tree((full,)))
        self.assertIn(BAR.rect,blocks)
        self.assertIsNone(logical_slot(BAR,blocks,BAR.monitor,1.,'left'))
    def test_missing_structure_is_not_empty_space(self):
        self.assertIsNone(occupancy(BAR.rect,tree(tray=False)))
        self.assertIsNone(occupancy(BAR.rect,tree(apps=False)))
        # A Start button by itself is not evidence of a complete task list.
        self.assertIsNone(occupancy(BAR.rect,tree(apps=False,extra=(Element((-2000,1392,50,48),50000,'StartButton'),))))
        self.assertIsNone(occupancy(BAR.rect,tree(root_rect=(0,0,10,10))))
    def test_unknown_popup_or_invalid_bounds_fail_closed(self):
        for rect in ((-300,1360,200,80),(-300,1300,200,40),(0,0,0,0)):
            self.assertIsNone(occupancy(BAR.rect,tree((Element(rect,50000),))))
    def test_offscreen_leaf_does_not_create_occupied_slot(self):
        self.assertEqual(occupancy(BAR.rect,tree((Element((0,0,0,0),50000,offscreen=True),))),
                         occupancy(BAR.rect,tree()))
    def test_visible_widget_search_and_other_buttons_are_reserved(self):
        blocks=occupancy(BAR.rect,tree((Element((-2560,1392,120,48),50000),)))
        self.assertEqual(logical_slot(BAR,blocks,BAR.monitor,1.,'left'),(-2435,1392,420,48))
    def test_secondary_monitor_win11_omnibutton_tray_topology(self):
        # Exact Win11 26200 secondary monitor structure (Shell_SecondaryTrayWnd):
        # TaskList buttons + direct SystemTray.OmniButton without SystemTrayFrame/TrayNotifyWnd.
        sec=Bar(2294076,12672,r'\\.\DISPLAY2',(2560,970,1920,48),(2560,-62,1920,1080))
        tree2=Element((2560,970,1920,48),50033,children=(
            Element((2560,970,1920,48),50033,class_name='Windows.UI.Input.InputSite.WindowClass',children=(
                Element((2560,970,1920,48),50033,automation_id='TaskbarFrame',children=(
                    Element((3278,970,45,48),50000,automation_id='StartButton',class_name='ToggleButton'),
                    Element((3367,970,44,48),50000,class_name='Taskbar.TaskListButtonAutomationPeer'),
                )),
                Element((4408,970,64,48),50000,automation_id='SystemTrayIcon',class_name='SystemTray.OmniButton'),
            )),
            Element((3322,970,220,48),50033,class_name='MSTaskListWClass'),
        ))
        blocks=occupancy(sec.rect,tree2)
        self.assertIsNotNone(blocks)
        self.assertEqual(logical_slot(sec,blocks,(2560,-62,1920,1080),1.,'left'),(2560,970,420,48))
        self.assertIsNotNone(logical_slot(sec,blocks,(2560,-62,1920,1080),1.,'right'))

    def test_windows10_primary_and_secondary_taskbar_uia_topology(self):
        # Win10 22H2 (19045): MSTaskListWClass ToolBar (50031) spans the full vacant space
        # between Search and TrayNotifyWnd while its children hold the real app buttons.
        from unittest.mock import patch
        win10_bar=Bar(1001,2002,r'\\.\DISPLAY1',(0,1040,1920,40),(0,0,1920,1080))
        win10_tree=Element((0,1040,1920,40),50032,children=(
            Element((0,1040,48,40),50000,class_name='Start'),
            Element((48,1040,40,40),50000,class_name='TrayDummySearchControl'),
            Element((88,1040,1632,40),50031,class_name='MSTaskListWClass',children=(
                Element((88,1040,48,40),50000),
                Element((136,1040,48,40),50000),
                Element((184,1040,48,40),50000),
                Element((232,1040,48,40),50000),
            )),
            Element((1720,1040,200,40),50033,class_name='TrayNotifyWnd',children=(
                Element((1760,1040,70,40),50000,class_name='TrayClockWClass'),
                Element((1830,1040,90,40),50000,class_name='TrayShowDesktopButtonWClass'),
            )),
        ))
        blocks=occupancy(win10_bar.rect,win10_tree)
        self.assertIsNotNone(blocks)
        self.assertNotIn((88,1040,1632,40),blocks)
        self.assertEqual(logical_slot(win10_bar,blocks,(0,0,1920,1080),1.,'left',desired=420),(285,1040,420,40))
        self.assertEqual(logical_slot(win10_bar,blocks,(0,0,1920,1080),1.,'right',desired=420),(1335,1040,420,40))
        self.assertEqual(logical_slot(win10_bar,blocks,(0,0,1920,1080),1.,'left',desired=80),(285,1040,80,40))
        with patch('taskbar_widget.sys.platform','win32'), patch('taskbar_widget.sys.getwindowsversion',return_value=NS(build=19045)):
            self.assertTrue(win11_supported())
        with patch('taskbar_widget.sys.platform','win32'), patch('taskbar_widget.sys.getwindowsversion',return_value=NS(build=22631)):
            self.assertTrue(win11_supported())
        with patch('taskbar_widget.sys.platform','win32'), patch('taskbar_widget.sys.getwindowsversion',return_value=NS(build=9600)):
            self.assertFalse(win11_supported())

class DPI(unittest.TestCase):
    def test_physical_to_logical_with_nonzero_origin(self):
        for scale in (1.,1.25,1.5,1.75,2.):
            # Use physical monitor offsets unrelated to Qt's logical origin.
            # Sizes alone are scaled; origin comes from QScreen.
            w,h=int(1600*scale),int(900*scale)
            x,y=-w,300
            bar=Bar(11,22,'monitor',(x,y+h-int(48*scale),w,int(48*scale)),(x,y,w,h))
            bx,by,bw,bh=bar.rect
            blocks=((bx+int(500*scale),by,int(520*scale),bh),(bx+int(1400*scale),by,int(200*scale),bh))
            left=logical_slot(bar,blocks,(-1750,100,1600,900),scale,'left')
            right=logical_slot(bar,blocks,(-1750,100,1600,900),scale,'right')
            self.assertEqual(left,(-1750,952,420,48))
            self.assertEqual(right[1],952)
            self.assertGreaterEqual(right[2],180)
            self.assertLessEqual(right[0]+right[2],-1750+1400-5)
    def test_monitor_identity_or_unique_geometry(self):
        self.assertEqual(select_bar([BAR],BAR.device,BAR.monitor,1.),BAR)
        self.assertEqual(select_bar([BAR],'friendly monitor',(-2560,0,2048,1152),1.25),BAR)
        self.assertIsNone(select_bar([BAR],'friendly monitor',(0,0,2048,1152),1.25))
        other=Bar(99,22,'other',BAR.rect,BAR.monitor)
        self.assertIsNone(select_bar([BAR,other],'friendly monitor',BAR.monitor,1.))
    def test_inward_rounding_and_compact(self):
        b=Bar(11,22,'X',(0,1125-60,1000,60),(0,0,1000,1125))
        slot=logical_slot(b,((0,1065,150,60),(500,1065,500,60)),(0,0,800,900),1.25,'left')
        self.assertIsNotNone(slot)
        self.assertGreaterEqual(slot[0]*1.25,157)
        self.assertLessEqual((slot[0]+slot[2])*1.25,493)
        self.assertLess(slot[2],420)
    def test_unknown_dpi_autohide_vertical_and_no_space(self):
        blocks=occupancy(BAR.rect,tree())
        self.assertIsNone(logical_slot(BAR,blocks,BAR.monitor,1.25,'left'))
        for rect in ((-2560,1438,2560,2),(-2560,1430,2560,48),(-2560,0,48,1440)):
            self.assertIsNone(logical_slot(Bar(11,22,'X',rect,BAR.monitor),blocks,BAR.monitor,1.,'left'))
        self.assertIsNone(logical_slot(BAR,(BAR.rect,),BAR.monitor,1.,'left'))
    def test_minimum_64px_across_integer_and_fractional_dpi(self):
        for scale in (1.0,1.25,1.5,1.75):
            sw,sh=1600,900
            mw,mh=int(round(sw*scale)),int(round(sh*scale))
            bh=int(round(40*scale))
            mx,my=0,0
            by=mh-bh
            bar=Bar(11,22,'win10',(mx,by,mw,bh),(mx,my,mw,mh))
            left_app=(mx,by,int(round(200*scale)),bh)
            tray=(mx+int(round(1350*scale)),by,mw-int(round(1350*scale)),bh)
            blocks=(left_app,tray)
            free_l=left_app[0]+left_app[2]
            free_r=tray[0]
            for desired in (64,65):
                for side in ('left','right'):
                    slot=logical_slot(bar,blocks,(0,0,sw,sh),scale,side,desired=desired,minimum=64)
                    self.assertIsNotNone(slot,f'scale={scale} desired={desired} side={side}')
                    self.assertEqual(slot[2],desired,f'scale={scale} desired={desired} side={side}')
                    phys_l=slot[0]*scale
                    phys_r=(slot[0]+slot[2])*scale
                    self.assertGreaterEqual(phys_l,free_l)
                    self.assertLessEqual(phys_r,free_r)

class Policy(unittest.TestCase):
    def test_confirm_then_expire_change_or_unknown(self):
        p=SlotPolicy();slot=(0,0,420,48)
        self.assertIsNone(p.observe('one',slot,1,1))
        self.assertEqual(p.observe('one',slot,2,2),slot)
        self.assertEqual(p.current('one',4),slot)
        self.assertIsNone(p.current('one',7))
        self.assertIsNone(p.observe('one',slot,8,8))
        self.assertEqual(p.observe('one',slot,9,9),slot)
        self.assertIsNone(p.observe('one',(0,0,280,48),10,10))
        self.assertIsNone(p.observe('two',slot,11,11))
        self.assertIsNone(p.observe('two',None,12,12))
    def test_stale_or_future_results_cannot_be_applied(self):
        p=SlotPolicy()
        for at,now in ((1,10),(10,1)):
            self.assertIsNone(p.observe('one',(0,0,420,48),at,now))
            self.assertIsNone(p.current('one',now))

class Integration(unittest.TestCase):
    def test_non_destructive_widget_config(self):
        raw={'config_version':2,'x':50,'y':100,'w':275,'h':44,
             'theme':'custom','taskbar_widget_side':'bad','taskbar_widget_width':10000}
        defaults={'config_version':2,'w':340,'h':95,'taskbar_widget_side':'off',
                  'taskbar_widget_width':420,'taskbar_widget_monitor':''}
        cfg,_=migrate_config(raw,defaults)
        self.assertEqual((cfg['x'],cfg['y'],cfg['w'],cfg['h'],cfg['theme']),(50,100,275,44,'custom'))
        self.assertEqual((cfg['taskbar_widget_side'],cfg['taskbar_widget_width']),('off',1600))
    def test_widget_persistence_keeps_manual_geometry_and_presets(self):
        path=Path(__file__).resolve().parent.parent/'nathud.pyw'
        tree=ast.parse(path.read_text())
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
        methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_persist_geometry']
        save=Mock()
        ns={'save_config':save}
        exec(compile(ast.Module(body=methods,type_ignores=[]),'persist','exec'),ns)
        cfg={'x':101,'y':202,'w':333,'h':88,'strip_w':222,'strip_h':43,'is_cube':False}
        gui=NS(cfg=cfg,isMinimized=lambda:False,x=lambda:10,y=lambda:1392,
               width=lambda:420,height=lambda:48,_taskbar_widget_active=lambda:True,
               opacity=.88,pinned=True,window_layer_mode='top')
        ns['_persist_geometry'](gui)
        self.assertEqual((cfg['x'],cfg['y'],cfg['w'],cfg['h'],cfg['strip_w'],cfg['strip_h']),(101,202,333,88,222,43))
        self.assertEqual(cfg['opacity'],.88);save.assert_called_once()
    def test_alttab_suspend_does_not_snap_widget_back_to_floating_fallback(self):
        path=Path(__file__).resolve().parent.parent/'nathud.pyw'
        tree=ast.parse(path.read_text(encoding='utf-8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
        fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_taskbar_widget_tick')
        clock=[10.0]
        bar=BAR
        mon=NS(name=lambda:bar.device,geometry=lambda:bar.monitor,devicePixelRatio=lambda:1.0)
        slot=(0,1392,420,48)
        state={'allowed':True,'slot':slot,'geom':slot}
        ns={
            'time':NS(monotonic=lambda:clock[0]),
            'QApplication':NS(screens=lambda:[mon]),
            'select_bar':lambda bars,n,r,d:bar,
            'logical_slot':lambda b,occ,sr,d,s,w:state['slot'],
            'read_occupancy':Mock(),
        }
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'tick_test','exec'),ns)
        native=NS(taskbars=lambda:[bar],taskbar_repair_allowed=lambda h:state['allowed'],yield_topmost=Mock(),keep_above_taskbar=Mock())
        obj=NS(
            cfg={'taskbar_widget_monitor':bar.device,'taskbar_widget_side':'left','taskbar_widget_width':420},
            _desktop_native=native,
            _widget_job=NS(take=lambda:None,submit=Mock(return_value=True)),
            _widget_policy=SlotPolicy(),
            _widget_epoch=1,_widget_next_scan=0.,_widget_suspended=False,_widget_in_slot=True,
            _widget_last_slot=None,_widget_grace_until=0.,
            _rect_tuple=lambda g:tuple(g),
            geometry=lambda:state['geom'],
            setGeometry=Mock(side_effect=lambda *g:state.__setitem__('geom',g)),
            _widget_restore_fallback=Mock(),
        )
        obj._widget_last_slot=((bar,bar.monitor,1.0,'left',420),slot)
        # 1. Temporary Alt-Tab popup suspends Z-order
        state['allowed']=False
        ns['_taskbar_widget_tick'](obj,123)
        self.assertTrue(obj._widget_suspended)
        obj._widget_restore_fallback.assert_not_called()
        # 2. Alt-Tab ends: must stay on panel slot during re-verification grace window
        state['allowed']=True; clock[0]=10.2
        ns['_taskbar_widget_tick'](obj,123)
        self.assertFalse(obj._widget_suspended)
        obj._widget_restore_fallback.assert_not_called()
        self.assertEqual(state['geom'],slot)
        # 3. After grace expires with no confirmation, fallback restores floating pos
        clock[0]=20.5
        ns['_taskbar_widget_tick'](obj,123)
        obj._widget_restore_fallback.assert_called_once()
    def test_unsupported_platform_leaves_manual_mode(self):
        if sys.platform!='win32':self.assertFalse(win11_supported())
    def test_read_occupancy_handles_rpc_e_changed_mode_without_couninitialize(self):
        src=(Path(__file__).resolve().parent.parent/'taskbar_widget.py').read_text(encoding='utf-8')
        self.assertIn('-2147417850',src)
        self.assertIn('if initialized:CoUninitialize()',src)
        if sys.platform!='win32':return
        from taskbar_widget import read_occupancy
        found=WindowsDesktop().taskbars() if win11_supported() else []
        if not found:return
        import comtypes
        orig_init=comtypes.CoInitializeEx
        orig_uninit=comtypes.CoUninitialize
        uninit_calls=[]
        def sta_then_ok(*_a):
            raise OSError(22,'Cannot change thread mode after it is set',None,-2147417850)
        try:
            comtypes.CoInitializeEx=sta_then_ok
            comtypes.CoUninitialize=lambda: uninit_calls.append(1)
            res=read_occupancy(found[0])
            self.assertIsNotNone(res)
            self.assertEqual(uninit_calls,[])
        finally:
            comtypes.CoInitializeEx=orig_init
            comtypes.CoUninitialize=orig_uninit

    def test_cached_tree_excludes_own_process_owned_window(self):
        from taskbar_widget import _cached_tree
        class FakeRect:
            def __init__(self,x,y,w,h): self.left,self.top,self.right,self.bottom=x,y,x+w,y+h
        class FakeArr:
            def __init__(self,items): self._items=list(items); self.Length=len(self._items)
            def GetElement(self,i): return self._items[i]
        class FakeEl:
            def __init__(self,rect,pid,ctype=50033,aid='',cls='',off=False,children=()):
                self.CachedBoundingRectangle=FakeRect(*rect)
                self.CachedProcessId=pid
                self.CachedControlType=ctype
                self.CachedAutomationId=aid
                self.CachedClassName=cls
                self.CachedIsOffscreen=off
                self._children=FakeArr(children)
            def GetCachedChildren(self): return self._children
        # Owned NatHUD window at (0,1392,1099,48) with PID 9999 must be skipped
        owned_hud=FakeEl((0,1392,1099,48),9999,50032,cls='NatHUDWindow',children=(
            FakeEl((10,1400,30,30),9999,50000),
        ))
        shell_root=FakeEl((0,1392,2560,48),1234,50032,children=(
            owned_hud,
            FakeEl((1100,1392,360,48),1234,50033,aid='TaskList',children=(
                FakeEl((1100,1392,360,48),1234,50000),
            )),
            FakeEl((2200,1392,360,48),1234,50033,aid='SystemTrayFrame',children=(
                FakeEl((2200,1392,360,48),1234,50000),
            )),
        ))
        import time
        parsed=_cached_tree(shell_root,time.monotonic(),exclude_pid=9999)
        self.assertIsNotNone(parsed)
        blocks=occupancy((0,1392,2560,48),parsed)
        self.assertEqual(blocks,((1100,1392,360,48),(2200,1392,360,48)))
        slot=logical_slot(Bar(1,1234,r'\\.\DISPLAY1',(0,1392,2560,48),(0,0,2560,1440)),blocks,(0,0,2560,1440),1.,'left',2400)
        self.assertEqual(slot,(0,1392,1095,48))

if __name__=='__main__':unittest.main()
