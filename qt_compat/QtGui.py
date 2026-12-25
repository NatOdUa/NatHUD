from . import BINDING
if BINDING == "pyside6":
    from PySide6.QtGui import *
else:
    from PyQt6.QtGui import *
