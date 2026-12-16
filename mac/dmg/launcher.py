"""CODA SEO Crawler - standalone Mac app entry point.

Runs the crawler's web server inside the app (no Docker, no Python install
needed) and puts a small "SEO" item in the menu bar with Open / Quit.

- Single user on this Mac: local mode (no login), listening on 127.0.0.1
  only, so nobody else on the network can reach it.
- Crawls, settings and logs live in
  ~/Library/Application Support/CODA SEO Crawler (the app bundle is read-only).
- Opening the app again while it is running just opens the browser.
"""
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

APP_NAME = 'CODA SEO Crawler'
SUPPORT = os.path.join(os.path.expanduser('~/Library/Application Support'), APP_NAME)
LOGS = os.path.join(os.path.expanduser('~/Library/Logs'), APP_NAME)
STATE = os.path.join(SUPPORT, 'running.json')
BROWSERS = os.path.join(SUPPORT, 'browsers')


def _alive(port):
    try:
        # a static file: hitting /login would auto-log-in (a database write) on every check
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/static/css/styles.css', timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def _free_port(start=5001):
    for port in range(start, start + 50):
        with socket.socket() as s:
            try:
                s.bind(('127.0.0.1', port))
                return port
            except OSError:
                continue
    raise RuntimeError('No free port between 5001 and 5050')


def _secret_key():
    path = os.path.join(SUPPORT, 'secret_key')
    if not os.path.exists(path):
        with open(path, 'w') as f:
            f.write(secrets.token_hex(32))
        os.chmod(path, 0o600)
    return open(path).read().strip()


def _already_running():
    try:
        port = json.load(open(STATE))['port']
    except Exception:
        return None
    return port if _alive(port) else None


def _wait_until_up(port, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if _alive(port):
            return True
        time.sleep(0.3)
    return False


def _chromium_installed():
    return os.path.isdir(BROWSERS) and any(n.startswith('chromium') for n in os.listdir(BROWSERS))


def _install_chromium():
    """Download Chromium for "Enable JavaScript" crawls, using the Playwright
    driver bundled in the app."""
    from playwright._impl._driver import compute_driver_executable, get_driver_env
    driver = compute_driver_executable()
    cmd = list(driver) if isinstance(driver, tuple) else [str(driver)]
    env = {**get_driver_env(), **os.environ}
    return subprocess.run(cmd + ['install', 'chromium'], env=env, capture_output=True, text=True)


def main():
    os.makedirs(SUPPORT, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)

    port = _already_running()
    if port:
        webbrowser.open(f'http://localhost:{port}')
        return

    port = _free_port()
    os.environ.update({
        'LIBRECRAWL_DATA_DIR': SUPPORT,
        'PLAYWRIGHT_BROWSERS_PATH': BROWSERS,
        'LOCAL_MODE': 'true',
        'HOST': '127.0.0.1',
        'PORT': str(port),
        'NO_BROWSER': 'true',
        'SECRET_KEY': _secret_key(),
    })
    log = open(os.path.join(LOGS, 'server.log'), 'a', buffering=1)
    sys.stdout = sys.stderr = log
    print(f'\n==== {time.ctime()} starting on port {port} ====')
    sys.argv = sys.argv[:1]

    if getattr(sys, 'frozen', False):
        os.chdir(sys._MEIPASS)  # templates and static files live here

    import main as server  # the crawler's Flask app

    # main() registers signal handlers, which only work on the main thread;
    # the menu bar owns the main thread here.
    real_signal = signal.signal
    signal.signal = lambda *a, **k: None

    def run():
        try:
            server.main()
        except BaseException as e:  # noqa: BLE001
            print('server stopped:', repr(e))
    threading.Thread(target=run, daemon=True).start()
    signal.signal = real_signal

    url = f'http://localhost:{port}'
    with open(STATE, 'w') as f:
        json.dump({'port': port, 'pid': os.getpid()}, f)

    import rumps

    class MenuApp(rumps.App):
        def __init__(self):
            super().__init__(APP_NAME, title='SEO', quit_button=None)
            self.menu = ['Open Crawler', None, 'Install JavaScript Rendering…',
                         'Show Saved Data', 'Show Logs', None, 'Quit CODA SEO Crawler']
            if _chromium_installed():
                self.menu['Install JavaScript Rendering…'].title = 'JavaScript Rendering Installed'

        @rumps.clicked('Open Crawler')
        def open_ui(self, _):
            webbrowser.open(url)

        @rumps.clicked('Show Saved Data')
        def show_data(self, _):
            subprocess.run(['open', SUPPORT])

        @rumps.clicked('Show Logs')
        def show_logs(self, _):
            subprocess.run(['open', LOGS])

        @rumps.clicked('Install JavaScript Rendering…')
        def install_js(self, item):
            if _chromium_installed():
                rumps.alert(APP_NAME, 'JavaScript rendering is already installed.')
                return
            if rumps.alert(APP_NAME, 'Crawling with "Enable JavaScript" needs a copy of Chromium '
                           '(about 150 MB download). Install it now?', ok='Install', cancel='Not now') != 1:
                return
            item.title = 'Installing JavaScript Rendering…'

            def work():
                r = _install_chromium()
                print(r.stdout[-2000:], r.stderr[-2000:])
                ok = r.returncode == 0 and _chromium_installed()
                item.title = 'JavaScript Rendering Installed' if ok else 'Install JavaScript Rendering…'
                rumps.notification(APP_NAME, '', 'JavaScript rendering is ready.' if ok
                                   else 'Chromium download failed - see Show Logs.')
            threading.Thread(target=work, daemon=True).start()

        @rumps.clicked('Quit CODA SEO Crawler')
        def quit_app(self, _):
            try:
                server.graceful_shutdown(None, None)  # pauses running crawls so they can resume
            except BaseException:
                pass
            try:
                os.remove(STATE)
            except OSError:
                pass
            rumps.quit_application()
            os._exit(0)

    app = MenuApp()

    def open_when_ready():
        if _wait_until_up(port):
            webbrowser.open(url)
        else:
            rumps.notification(APP_NAME, 'The crawler did not start',
                               'Opening the logs folder - send server.log to Warren.')
            subprocess.run(['open', LOGS])
    threading.Thread(target=open_when_ready, daemon=True).start()
    app.run()


if __name__ == '__main__':
    main()
