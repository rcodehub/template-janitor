import json
import os

from conftest import H, KEY, FakeDocker


def test_unused_detection_uses_filename_and_xml_name(client):
    r = client.post("/api/templates/cleanup", json={"dry_run": True}, headers=H).json
    assert [t["filename"] for t in r["unused_templates"]] == ["my-oldapp.xml"]


def test_cleanup_refuses_when_docker_unreachable(env):
    app, tpl, *_ = env
    app.docker_client = None
    app.get_docker_client = lambda: None
    c = app.app.test_client()
    r = c.post("/api/templates/cleanup", json={"dry_run": False}, headers=H)
    assert r.status_code == 503
    assert len(os.listdir(tpl)) == 4


def test_cleanup_only_deletes_on_explicit_false(client, env):
    tpl = env[1]
    client.post("/api/templates/cleanup", json={"dry_run": "false"}, headers=H)
    assert (tpl / "my-oldapp.xml").exists()
    r = client.post("/api/templates/cleanup", json={"dry_run": False}, headers=H).json
    assert r["deleted"] == ["my-oldapp.xml"]
    assert not (tpl / "my-oldapp.xml").exists()
    assert any((env[2] / "auto-cleanup").rglob("my-oldapp.xml"))


def test_auth_header_only_and_throttle(client):
    assert client.get("/api/stats", headers=H).status_code == 200
    assert client.get(f"/api/stats?api_key={KEY}").status_code == 401
    codes = [client.get("/api/stats", headers={"X-API-Key": "bad"}).status_code for _ in range(12)]
    assert codes[-1] == 429


def test_health_details_need_key(client):
    public = client.get("/api/health").json
    assert "backup_dir" not in public
    assert "backup_dir" in client.get("/api/health", headers=H).json


def test_inspect_env_redacted(client):
    env_vars = client.get("/api/containers/plex", headers=H).json["Config"]["Env"]
    assert env_vars == ["SECRET=***"]


def test_edit_validates_xml(client):
    assert client.put("/api/templates/my-plex.xml/edit", json={"content": "<a>"}, headers=H).status_code == 400
    assert client.put("/api/templates/my-plex.xml/edit",
                      json={"content": "<!DOCTYPE x><Container/>"}, headers=H).status_code == 400
    ok = client.put("/api/templates/my-plex.xml/edit",
                    json={"content": "<Container><Name>plex</Name></Container>"}, headers=H)
    assert ok.status_code == 200


def test_backup_mapping_restore_and_listing(client, env):
    bak = env[2]
    assert client.post("/api/backups", json={"name": "t1"}, headers=H).status_code == 200
    assert client.post("/api/backups", json={"name": "t1"}, headers=H).status_code == 409
    mapping = json.loads((bak / "t1" / "container-template-mapping.json").read_text())
    assert {m["container"]: m["template"] for m in mapping}["plex"] == "my-plex"
    assert [b["name"] for b in client.get("/api/backups", headers=H).json] == ["t1"]
    assert client.post("/api/backups/t1/restore", headers=H).json["restored_count"] == 4
    assert (bak / "pre-restore").is_dir()


def test_blank_api_key_is_generated_and_persisted(tmp_path, monkeypatch):
    import importlib
    import sys
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    monkeypatch.setenv("API_KEY", "")
    monkeypatch.setenv("CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TEMPLATE_DIR", str(tmp_path))
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "b"))
    sys.modules.pop("app", None)
    import app
    importlib.reload(app)
    assert len(app.API_KEY) >= 32
    assert (cfg / "api_key").read_text().strip() == app.API_KEY
    sys.modules.pop("app", None)
    import app as app2
    importlib.reload(app2)
    assert app2.API_KEY == app.API_KEY
