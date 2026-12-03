"""Securely store a Gemini API key in .env (input is hidden). Used by setup.bat; safe to rerun."""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.config import get_api_key, mask_key, save_api_key  # noqa: E402

current = get_api_key()
if current:
    print(f"A Gemini API key is already configured ({mask_key(current)}).")
    if input("Replace it? [y/N] ").strip().lower() != "y":
        sys.exit(0)
print("Paste your Gemini API key (get one free at https://aistudio.google.com/apikey).")
print("Tip: create it in a Google Cloud project WITHOUT billing for strict free-only use.")
print("Leave empty to skip - you can add it later in the app under Settings.")
key = getpass.getpass("Gemini API key (hidden): ").strip()
if not key:
    print("Skipped.")
    sys.exit(0)
try:
    save_api_key(key)
    print(f"Saved {mask_key(key)} to .env")
except ValueError as exc:
    print(f"Not saved: {exc}")
    sys.exit(1)
