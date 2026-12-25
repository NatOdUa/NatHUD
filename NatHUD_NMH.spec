# -*- mode: python ; coding: utf-8 -*-
a=Analysis(['nathud_nmh.py'],pathex=[],binaries=[],datas=[],hiddenimports=[],hookspath=[],hooksconfig={},runtime_hooks=[],excludes=['PyQt6','PySide6','requests','aiohttp','numpy','scipy'],noarchive=False)
pyz=PYZ(a.pure)
# Console mode required for native stdin/stdout framing; Chrome starts the host.
exe=EXE(pyz,a.scripts,a.binaries,a.datas,[],name='nathud-nmh',debug=False,strip=False,upx=False,console=True)
