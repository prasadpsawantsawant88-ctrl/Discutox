"""Initialise the database and validate prompt/model/workflow configuration (used by setup.bat)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
ok = True
try:
    from app.storage.db import Database
    db = Database()
    print(f"[ok] Database ready at {db.path}")
except Exception as exc:
    ok = False
    print(f"[!!] Database: {exc}")
try:
    from app.prompt_engine.registry import PromptRegistry
    reg = PromptRegistry()
    tasks = sum(1 for p in reg.prompts.values() if p.kind == "task")
    mods = sum(1 for p in reg.prompts.values() if p.kind == "module")
    print(f"[ok] Prompt registry valid: {tasks} task prompts, {mods} category modules, {len(reg.core)} core rule blocks")
except Exception as exc:
    ok = False
    print(f"[!!] Prompt registry: {exc}")
try:
    from app.ai.model_registry import ModelRegistry
    from app.prompt_engine.workflow import WorkflowRunner, workflow_catalogue
    reg = ModelRegistry()
    print(f"[ok] Model rules loaded ({len(reg.models)} seed models; real list is discovered from your key)")
    for w in workflow_catalogue():
        WorkflowRunner(w["id"])
    print(f"[ok] {len(workflow_catalogue())} research workflows valid")
except Exception as exc:
    ok = False
    print(f"[!!] Config: {exc}")
frontend = Path(__file__).resolve().parents[1] / "frontend" / "out" / "index.html"
print("[ok] Frontend build found" if frontend.exists() else "[!!] Frontend build missing (frontend/out). Install Node.js 18+ and rerun setup.bat")
sys.exit(0 if ok else 1)
