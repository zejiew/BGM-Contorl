# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all, collect_data_files

ytdlp_datas, ytdlp_binaries, ytdlp_hiddenimports = collect_all("yt_dlp")
certifi_datas = collect_data_files("certifi")

datas = [
    ("assets/app_icon.ico", "assets"),
    ("assets/app_icon.png", "assets"),
    *ytdlp_datas,
    *certifi_datas,
]

binaries = [
    *ytdlp_binaries,
]

hiddenimports = [
    "PySide6.QtSvg",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNetwork",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    *ytdlp_hiddenimports,
]

excludes = [
    # Other Qt bindings & GUI toolkits
    "PyQt5",
    "PyQt6",
    "tkinter",
    "wx",
    # Heavy unrelated packages that may exist in the Python environment
    "torch",
    "torchvision",
    "torchaudio",
    "scipy",
    "numpy",
    "pandas",
    "matplotlib",
    "sklearn",
    "scikit-learn",
    "skimage",
    "cv2",
    "diffusers",
    "transformers",
    "tokenizers",
    "safetensors",
    "ctranslate2",
    "faster_whisper",
    "streamlit",
    "fastapi",
    "uvicorn",
    "starlette",
    "sympy",
    "statsmodels",
    "seaborn",
    "altair",
    "h5py",
    "xarray",
    "PIL.ImageQt",
    # Unused heavy PySide6 modules (keep QtWebEngine for built-in Chrome!)
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtQuick3D",
    "PySide6.QtDesigner",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSql",
    "PySide6.QtTest",
]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="樱音配乐管理器",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app_icon.ico",
)
