"""Wait until the server answers /api/health (used by start.bat)."""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.config import port  # noqa: E402

url = f"http://127.0.0.1:{port()}/api/health"
deadline = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 45)
while time.time() < deadline:
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            data = json.loads(r.read())
            print(f"DISCUTOX {data['version']} is running at http://127.0.0.1:{port()}")
            if not data.get("gemini_configured"):
                print("Note: no Gemini API key yet - add it under Settings in the app.")
            sys.exit(0)
    except Exception:
        time.sleep(1)
print("DISCUTOX did not start in time. See data/discutox.log and the 'DISCUTOX server' window for details.")
sys.exit(1)
