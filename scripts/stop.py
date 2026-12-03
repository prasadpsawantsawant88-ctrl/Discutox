"""Stop a running DISCUTOX server started by start.bat."""
import os
import signal
import sys
from pathlib import Path

PID = Path(__file__).resolve().parents[1] / "data" / "discutox.pid"
if not PID.exists():
    print("DISCUTOX does not appear to be running (no PID file).")
    sys.exit(0)
pid = int(PID.read_text().strip() or 0)
try:
    if os.name == "nt":
        import subprocess
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        os.kill(pid, signal.SIGTERM)
    print(f"Stopped DISCUTOX (PID {pid}).")
except (ProcessLookupError, OSError):
    print("DISCUTOX was not running.")
try:
    PID.unlink()
except OSError:
    pass
