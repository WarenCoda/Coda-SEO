# PyInstaller spec for the standalone Mac app. Build with mac/dmg/build_dmg.sh
import os
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

ROOT = os.path.abspath(os.path.join(SPECPATH, '..', '..'))
VERSION = os.environ.get('APP_VERSION', '1.0.0')

a = Analysis(
    [os.path.join(SPECPATH, 'launcher.py')],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, 'web'), 'web'), (os.path.join(ROOT, 'main.py'), '.')]
          + collect_data_files('playwright'),
    hiddenimports=['main', 'waitress', 'rumps'] + collect_submodules('src'),
    excludes=['tkinter', 'pytest', 'IPython'],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='CODA SEO Crawler',
          console=False, argv_emulation=False, target_arch='arm64')
coll = COLLECT(exe, a.binaries, a.datas, name='CODA SEO Crawler')
app = BUNDLE(
    coll,
    name='CODA SEO Crawler.app',
    icon=os.path.join(ROOT, 'mac', 'AppIcon.icns'),
    bundle_identifier='com.codacomms.seocrawler',
    version=VERSION,
    info_plist={
        'CFBundleShortVersionString': VERSION,
        'LSUIElement': True,             # menu bar only, no Dock icon
        'LSMinimumSystemVersion': '12.0',
        'NSHumanReadableCopyright': 'CODA. Built on LibreCrawl (MIT licence).',
    },
)
