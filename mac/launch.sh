#!/bin/bash
# Start CODA SEO Crawler and open it in the browser.
# Used by "CODA SEO Crawler.app" (built by mac/build_app.sh); can also be run directly.
# Starts Docker Desktop if it isn't running, then the crawler container on port 5001.

export PATH="/usr/local/bin:/opt/homebrew/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
DIR="$(cd "$(dirname "$0")/.." && pwd)"
PORT=5001
URL="http://localhost:$PORT"

notify() { osascript -e "display notification \"$1\" with title \"CODA SEO Crawler\"" >/dev/null 2>&1; }
fail() { osascript -e "display alert \"CODA SEO Crawler\" message \"$1\" as critical" >/dev/null 2>&1; exit 1; }
is_up() { [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "$URL/login")" = 200 ]; }

# Already running: just open it
if is_up; then open "$URL"; exit 0; fi

command -v docker >/dev/null || fail "Docker isn't installed. Install Docker Desktop from docker.com, then try again."

if ! docker info >/dev/null 2>&1; then
    notify "Starting Docker..."
    open -a Docker || fail "Couldn't open Docker Desktop."
    for _ in $(seq 1 90); do docker info >/dev/null 2>&1 && break; sleep 2; done
    docker info >/dev/null 2>&1 || fail "Docker didn't start within 3 minutes. Open Docker Desktop, wait for it to finish starting, then try again."
fi

notify "Starting the crawler..."
cd "$DIR" || fail "Can't find the crawler folder: $DIR"
EXTERNAL_PORT=$PORT docker compose up -d >/tmp/coda-seo-crawler.log 2>&1 \
    || fail "The crawler didn't start. Details are in /tmp/coda-seo-crawler.log"

for _ in $(seq 1 90); do is_up && break; sleep 2; done
is_up || fail "The crawler started but isn't answering yet. Try again in a minute."
open "$URL"
