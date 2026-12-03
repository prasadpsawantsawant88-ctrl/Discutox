import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_tmp = tempfile.mkdtemp(prefix="discutox_test_")
os.environ["DISCUTOX_DATA_DIR"] = _tmp
os.environ["DISCUTOX_ENV_FILE"] = str(Path(_tmp) / ".env")
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("GOOGLE_API_KEY", None)

import pytest  # noqa: E402

from app.ai.model_health import ModelHealth  # noqa: E402
from app.ai.model_registry import ModelRegistry  # noqa: E402
from app.ai.model_router import ModelRouter  # noqa: E402
from app.core.services import AppState  # noqa: E402
from app.core.settings import UserSettings  # noqa: E402
from app.prompt_engine.registry import PromptRegistry  # noqa: E402
from app.storage.db import Database  # noqa: E402

from tests.fakes import FakeBackend, FakeConnector, FakeFetcher, FakeSearch  # noqa: E402


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


async def no_sleep(_s: float) -> None:
    return None


@pytest.fixture
def db():
    return Database(":memory:")


@pytest.fixture
def settings_obj():
    return UserSettings()


def make_router(db, backend, settings=None, clock=None):
    settings = settings or UserSettings()
    reg = ModelRegistry()
    health = ModelHealth(clock=clock) if clock else ModelHealth()
    r = ModelRouter(db, lambda: settings, backend=backend, registry=reg, health=health, sleep=no_sleep)
    reg.apply_discovery(backend.models)
    return r


@pytest.fixture
def state_factory(db):
    def factory(backend=None, search=None, connector=None, fetcher=None, settings=None):
        backend = backend or FakeBackend()
        s = settings or UserSettings(enable_connectors=["hackernews"])
        router = make_router(db, backend, s)
        st = AppState(db=db, prompts=PromptRegistry(), router=router)
        st._settings_cache = s
        search = search or FakeSearch()
        fetch = fetcher or FakeFetcher()
        con = connector or FakeConnector()
        st.search_providers = lambda ctx: [search]          # type: ignore[assignment]
        st.connectors = lambda: {"hackernews": con}          # type: ignore[assignment]
        st.fetcher = lambda: fetch                           # type: ignore[assignment]
        st._fakes = {"backend": backend, "search": search, "fetcher": fetch, "connector": con}  # type: ignore[attr-defined]
        return st
    return factory
