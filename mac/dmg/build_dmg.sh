#!/bin/bash
# Build "CODA SEO Crawler.dmg": a standalone Apple Silicon app that needs no
# Docker or Python on the teammate's Mac.
#
#   ./mac/dmg/build_dmg.sh            -> dist/CODA SEO Crawler <version>.dmg
#
# Needs (on the build Mac only): Homebrew Python 3.12 (brew install python@3.12)
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"
NAME="CODA SEO Crawler"
VERSION="${APP_VERSION:-$(date +%Y.%m.%d)}"
PY="${PYTHON:-/opt/homebrew/bin/python3.12}"

if [ ! -x build/venv/bin/python ]; then
  echo "==> Creating build environment"
  "$PY" -m venv build/venv
  build/venv/bin/pip -q install --upgrade pip
fi
build/venv/bin/pip -q install -r requirements.txt pyinstaller rumps

echo "==> Building app ($VERSION)"
rm -rf "dist/$NAME.app"
( cd mac/dmg && APP_VERSION="$VERSION" "$ROOT/build/venv/bin/pyinstaller" --noconfirm --clean \
    --log-level WARN --distpath "$ROOT/dist" --workpath "$ROOT/build/pyi" coda.spec )

echo "==> Signing (ad hoc)"
codesign --force --deep --sign - "dist/$NAME.app"
codesign --verify --deep --strict "dist/$NAME.app"

echo "==> Making DMG"
STAGE="build/dmg-stage"
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp -R "dist/$NAME.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp mac/dmg/INSTALL.txt "$STAGE/READ ME FIRST.txt"
DMG="dist/$NAME $VERSION.dmg"
rm -f "$DMG"
hdiutil create -quiet -volname "$NAME" -srcfolder "$STAGE" -format UDZO -fs HFS+ "$DMG"
echo "==> Done: $DMG ($(du -h "$DMG" | cut -f1))"
