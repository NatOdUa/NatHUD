"""Explicit Qt binding selection. Never mix Qt bindings in a single process."""
import os
BINDING=os.environ.get('NATHUD_QT_BINDING','pyqt6').strip().casefold()
if BINDING not in ('pyqt6','pyside6'):
    raise ValueError('Unsupported NATHUD_QT_BINDING')
