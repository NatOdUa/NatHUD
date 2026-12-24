from . import BINDING
if BINDING == "pyside6":
    from PySide6.QtCore import *
else:
    from PyQt6.QtCore import *
if BINDING == 'pyside6':
    pyqtSignal=Signal
    pyqtSlot=Slot
    pyqtProperty=Property
