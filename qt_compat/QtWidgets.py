from . import BINDING
if BINDING == "pyside6":
    from PySide6.QtWidgets import *
else:
    from PyQt6.QtWidgets import *
