"""Where the app keeps its database and archives.

Defaults to ./data next to main.py (what Docker mounts). The Mac app sets
LIBRECRAWL_DATA_DIR to ~/Library/Application Support/... because the app
bundle itself is read-only."""
import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get('LIBRECRAWL_DATA_DIR') or os.path.join(APP_DIR, 'data')
DB_FILE = os.path.join(DATA_DIR, 'users.db')
