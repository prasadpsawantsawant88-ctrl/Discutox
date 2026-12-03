"""Start the DISCUTOX server (used by start.bat). Writes data/discutox.pid so stop.bat can stop it."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.chdir(ROOT / "backend")

from app.core.config import DATA_DIR, host, port  # noqa: E402

DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "discutox.pid").write_text(str(os.getpid()))
try:
    import uvicorn
    uvicorn.run("app.main:app", host=host(), port=port(), log_level="info", proxy_headers=False)
finally:
    try:
        (DATA_DIR / "discutox.pid").unlink()
    except OSError:
        pass
