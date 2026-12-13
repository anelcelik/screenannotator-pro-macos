# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Screen Annotator Pro for Mac — a folder build wrapped
# in "Screen Annotator Pro.app". Build with macos/build.sh, which also puts
# sap-helper and ffmpeg into Contents/MacOS and signs everything.
#
#   SAP_VERSION   CFBundleShortVersionString (default 1.0.0)
#   SAP_BUILD     CFBundleVersion — must go up with every App Store upload
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
APP = os.path.join(ROOT, 'app')
sys.path.insert(0, APP)
import build_filters as _bf     # shared, tested drop rules

VERSION = os.environ.get('SAP_VERSION', '1.0.0')
BUILD = os.environ.get('SAP_BUILD', '1')
ICNS = os.path.join(ROOT, 'build', 'AppIcon.icns')

datas = [(os.path.join(APP, 'THIRD_PARTY_NOTICES.txt'), 'licenses')]
for name in ('ffmpeg-LICENSE.txt', 'ffmpeg-README.txt'):
    path = os.path.join(ROOT, 'vendor', name)
    if os.path.isfile(path):
        datas.append((path, 'licenses'))

# Qt plugins nothing loads. Whole plugin folders only: dropping a framework's
# binary while PyInstaller keeps the framework's folder leaves broken links
# inside the bundle, and codesign then refuses the app.
MAC_DROP_PLUGIN_DIRS = (
    '/plugins/imageformats/',       # PNG is built into QtGui; nothing else is read
    '/plugins/iconengines/',        # SVG icons (QtSvg)
    '/plugins/tls/',                # QtNetwork
    '/plugins/networkinformation/', # QtNetwork
    '/plugins/generic/', '/plugins/platforminputcontexts/',
    '/plugins/platforms/libqminimal', '/plugins/platforms/libqwebgl',
    '/plugins/platforms/libqvnc',
)


def keep_binary(dest):
    path = '/' + dest.replace('\\', '/')
    return _bf.keep_binary(dest) and not any(d in path for d in MAC_DROP_PLUGIN_DIRS)


a = Analysis(
    [os.path.join(APP, 'annotate.py')],
    pathex=[APP],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'shiboken6',
        'video_recorder', 'hotkeys', 'platform_mac', 'platform_win', 'mac_helper',
        'ocr_mac', 'redact_finder', 'dock_toolbar',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtNetwork', 'PySide6.QtSql', 'PySide6.QtTest', 'PySide6.QtXml',
        'PySide6.QtDBus', 'PySide6.QtPrintSupport', 'PySide6.QtQml',
        'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtSvg',
        'PySide6.QtSvgWidgets', 'PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets',
        'PySide6.QtConcurrent', 'PySide6.QtDesigner', 'PySide6.QtHelp',
        'PySide6.QtUiTools', 'PySide6.QtPdf',
        # Windows- and Linux-only paths of the app
        'winrt', 'pyaudiowpatch', 'pynput', 'ocr_win',
        'tkinter', '_tkinter', 'curses', 'lib2to3', 'test', 'unittest',
        'PIL', 'numpy',
        # No network code at all: OpenSSL stays out (hashlib has its own)
        'ssl', '_ssl', '_hashlib',
    ],
    noarchive=False,
    target_arch='arm64',
)

a.binaries = TOC(_bf.filter_toc(a.binaries, keep_binary))
a.datas = TOC(_bf.filter_toc(a.datas, _bf.keep_data))

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ScreenAnnotatorPro',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                  # UPX and code signing don't mix
    console=False,
    argv_emulation=False,
    target_arch='arm64',
    codesign_identity=None,     # build.sh signs, inside out
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='ScreenAnnotatorPro',
)


def _tool(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              timeout=60).stdout.strip()
    except Exception:
        return ''


def _dt_xcode(version):
    """"16.2" → "1620", "26.0.1" → "2601": Xcode's own DTXcode format."""
    try:
        parts = [int(p) for p in (version.split('.') + ['0', '0'])[:3]]
        return f'{parts[0]:02d}{parts[1]}{parts[2]}'
    except ValueError:
        return ''


# What Xcode writes into every app it builds. App Store Connect reads these
# to check the app was built with a current SDK.
_xcode = _tool('xcodebuild', '-version').split()
_sdk = _tool('xcrun', '--sdk', 'macosx', '--show-sdk-version')
BUILT_WITH = {
    'DTCompiler': 'com.apple.compilers.llvm.clang.1_0',
    'DTPlatformName': 'macosx',
    'DTSDKName': f'macosx{_sdk}' if _sdk else 'macosx',
    'DTSDKBuild': _tool('xcrun', '--sdk', 'macosx', '--show-sdk-build-version'),
    'DTPlatformVersion': _sdk,
    'DTPlatformBuild': _tool('xcrun', '--sdk', 'macosx', '--show-sdk-build-version'),
    'DTXcode': _dt_xcode(_xcode[1]) if len(_xcode) > 1 else '',
    'DTXcodeBuild': _xcode[-1] if len(_xcode) > 3 else '',
    'BuildMachineOSBuild': _tool('sw_vers', '-buildVersion'),
}
BUILT_WITH = {k: v for k, v in BUILT_WITH.items() if v}

app = BUNDLE(
    coll,
    name='Screen Annotator Pro.app',
    icon=ICNS if os.path.isfile(ICNS) else None,
    bundle_identifier='com.casultra.screenannotatorpro',
    version=VERSION,
    info_plist={
        'CFBundleName': 'Screen Annotator Pro',
        'CFBundleDisplayName': 'Screen Annotator Pro',
        'CFBundleShortVersionString': VERSION,
        'CFBundleVersion': BUILD,
        'CFBundleDevelopmentRegion': 'en',
        'CFBundleSupportedPlatforms': ['MacOSX'],
        'LSMinimumSystemVersion': '14.0',
        'LSApplicationCategoryType': 'public.app-category.productivity',
        # A menu-bar app: no Dock icon, no menu bar of its own.
        'LSUIElement': True,
        'NSHighResolutionCapable': True,
        'NSSupportsAutomaticGraphicsSwitching': True,
        'NSPrincipalClass': 'NSApplication',
        'NSHumanReadableCopyright': '© 2026 Casultra',
        'NSCameraUsageDescription':
            'The webcam bubble shows your camera on screen, and in your recordings.',
        'NSMicrophoneUsageDescription':
            'Recordings can include your voice when “Record the microphone” is on.',
        'ITSAppUsesNonExemptEncryption': False,
        **BUILT_WITH,
    },
)
