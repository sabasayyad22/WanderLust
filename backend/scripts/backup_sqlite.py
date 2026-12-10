"""Create a consistent SQLite backup without stopping the app."""
import os, sqlite3
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/'.env')
url=os.getenv('DATABASE_URL',f'sqlite:///{ROOT / "wanderlust.db"}')
if not url.startswith('sqlite:///'):
    raise SystemExit('This helper backs up SQLite only. Use pg_dump for PostgreSQL.')
src=Path(url.removeprefix('sqlite:///'))
if not src.is_absolute(): src=(ROOT/src).resolve()
backup_dir=ROOT/'backups'; backup_dir.mkdir(exist_ok=True)
dest=backup_dir/f'wanderlust-{datetime.now().strftime("%Y%m%d-%H%M%S")}.sqlite3'
with sqlite3.connect(src) as source, sqlite3.connect(dest) as target:
    source.backup(target)
print(f'Backup created: {dest}')
