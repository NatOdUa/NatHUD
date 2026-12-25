"""Actual Qt6 construction/keyboard smoke; no main controller or user profile."""
from pathlib import Path
import os
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from qt_compat.QtCore import Qt,QEvent
from qt_compat.QtGui import QKeyEvent
from qt_compat.QtWidgets import QApplication,QWidget,QPushButton
from hud_dialogs import (NatAboutDialog,NatSmartLaunchDialog,NatButtonConfigDialog,
                         CustomThemeDialog,AutoRadiiDialog)
from hud_widgets import ClickSlider
from hud_render import create_default_cover_pixmap,decode_bounded_cover

app=QApplication([])
parent=QWidget()
parent.current_lang='en'
parent.cfg={}
writes=[]
def save(cfg):writes.append(dict(cfg))
# No Windows registry or actual settings touched.
dialogs=[
    NatAboutDialog(parent,lang='en',cfg={}),
    NatSmartLaunchDialog(parent,cfg={},on_save=save,autostart_get=lambda:False,autostart_set=lambda *_:None),
    NatButtonConfigDialog(parent,cfg={},on_save=save),
    CustomThemeDialog(parent),
    AutoRadiiDialog(parent,on_save=save),
]
for dialog in dialogs:
    assert dialog.windowTitle()
    assert dialog.findChildren(QPushButton)
    dialog.show()
    app.processEvents()
    assert not dialog.grab().isNull(), type(dialog).__name__
    dialog.close()
assert not writes
slider=ClickSlider(Qt.Orientation.Horizontal,parent)
slider.setRange(0,100);slider.setValue(50);slider.setSingleStep(5)
events=[]
slider.sliderPressed.connect(lambda:events.append('press'))
slider.sliderReleased.connect(lambda:events.append('release'))
app.sendEvent(slider,QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_Right,Qt.KeyboardModifier.NoModifier))
assert slider.value()==55 and events==['press','release'], (slider.value(),events)
app.sendEvent(slider,QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_Right,Qt.KeyboardModifier.NoModifier,'',True,1))
assert slider.value()==55 and events==['press','release']
assert not create_default_cover_pixmap(48,6,1.25).isNull()
assert decode_bounded_cover(b'not an image').isNull()
print('R4_QT_VIEWS_OK')
