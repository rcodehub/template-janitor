import importlib
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

KEY = "test-key"


class FakeContainer:
    removed = []

    def __init__(self, name):
        self.name = name
        self.id = "x" * 12
        self.status = "running"
        self.attrs = {"State": {"Status": "running"}, "Created": "2026-01-01",
                      "Config": {"Env": ["SECRET=hunter2"], "Image": name + ":latest"}}
        self.image = type("Img", (), {"tags": [name + ":latest"], "id": "abc"})()

    def start(self):
        pass

    stop = restart = start

    def remove(self, force=False):
        FakeContainer.removed.append((self.name, force))


class FakeDocker:
    def __init__(self, names):
        self.names = names
        outer = self

        class _Containers:
            @staticmethod
            def list(all=True):
                return [FakeContainer(n) for n in outer.names]

            @staticmethod
            def get(name):
                return FakeContainer(name)

        self.containers = _Containers()

    def ping(self):
        return True


@pytest.fixture()
def env(tmp_path, monkeypatch):
    tpl, bak, cfg = tmp_path / "tpl", tmp_path / "bak", tmp_path / "cfg"
    for d in (tpl, bak, cfg):
        d.mkdir()
    for name in ("plex", "radarr", "oldapp"):
        (tpl / f"my-{name}.xml").write_text(
            f'<?xml version="1.0"?><Container version="2"><Name>{name}</Name></Container>')
    (tpl / "my-sonarr.xml").write_text(
        '<?xml version="1.0"?><Container version="2"><Name>Sonarr-4k</Name></Container>')
    monkeypatch.setenv("TEMPLATE_DIR", str(tpl))
    monkeypatch.setenv("BACKUP_DIR", str(bak))
    monkeypatch.setenv("CONFIG_DIR", str(cfg))
    monkeypatch.setenv("API_KEY", KEY)
    sys.modules.pop("app", None)
    import app
    importlib.reload(app)
    app.docker_client = None
    return app, tpl, bak, cfg


@pytest.fixture()
def client(env):
    app = env[0]
    app.docker_client = FakeDocker(["plex", "radarr", "Sonarr-4k"])
    return app.app.test_client()


H = {"X-API-Key": KEY}


@pytest.fixture()
def noauth_client(tmp_path, monkeypatch):
    """App started with DISABLE_AUTH=true and a fake Docker."""
    tpl, bak, cfg = tmp_path / "tpl", tmp_path / "bak", tmp_path / "cfg"
    for d in (tpl, bak, cfg):
        d.mkdir()
    (tpl / "my-plex.xml").write_text('<Container><Name>plex</Name></Container>')
    monkeypatch.setenv("TEMPLATE_DIR", str(tpl))
    monkeypatch.setenv("BACKUP_DIR", str(bak))
    monkeypatch.setenv("CONFIG_DIR", str(cfg))
    monkeypatch.setenv("DISABLE_AUTH", "true")
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("ALLOWED_HOSTS", raising=False)
    sys.modules.pop("app", None)
    import app
    importlib.reload(app)
    app.docker_client = FakeDocker(["plex"])
    yield app.app.test_client(), app, cfg
    sys.modules.pop("app", None)
