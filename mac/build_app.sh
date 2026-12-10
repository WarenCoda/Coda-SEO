#!/bin/bash
# Build "CODA SEO Crawler.app": double-click it to start the crawler and open it.
#   ./mac/build_app.sh                 -> ~/Applications/CODA SEO Crawler.app
#   ./mac/build_app.sh /some/folder    -> /some/folder/CODA SEO Crawler.app
# The app runs mac/launch.sh from this folder, so keep the project where it is
# (rebuild the app if you move it).
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${1:-$HOME/Applications}"
APP="$DEST/CODA SEO Crawler.app"
chmod +x "$DIR/mac/launch.sh"
mkdir -p "$DEST"
rm -rf "$APP"
osacompile -o "$APP" -e "do shell script quoted form of \"$DIR/mac/launch.sh\""
if [ -f "$DIR/mac/AppIcon.icns" ]; then
    cp "$DIR/mac/AppIcon.icns" "$APP/Contents/Resources/applet.icns"
    touch "$APP"
fi
echo "Built: $APP"
