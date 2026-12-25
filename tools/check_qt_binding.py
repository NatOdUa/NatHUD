"""Explicit isolated Qt pilot, never loads personal profile or sends commands."""
from pathlib import Path
import os, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from qt_compat import BINDING
from qt_compat.QtCore import QObject, pyqtSignal, Qt
from qt_compat.QtGui import QImage
from qt_compat.QtWidgets import QApplication,QPushButton,QSlider
class Probe(QObject):
    result=pyqtSignal(int)
app=QApplication([]);probe=Probe();seen=[];probe.result.connect(seen.append);probe.result.emit(42)
button=QPushButton('NatHUD');button.setAccessibleName('Play');slider=QSlider(Qt.Orientation.Horizontal);slider.setValue(42)
assert seen==[42] and slider.value()==42 and button.accessibleName()=='Play'
assert not QImage(16,16,QImage.Format.Format_ARGB32).isNull()
app.processEvents();print('QT_BINDING_PILOT_OK',BINDING)
