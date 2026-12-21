import pytest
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


# ---------------------------------------------------------------- update check
class _Resp:
    def __init__(self, status, data=None):
        self.status_code, self._data = status, data

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _mock_github(monkeypatch, app, routes):
    def fake_get(url, **kwargs):
        for suffix, resp in routes.items():
            if url.endswith(suffix) or suffix in url:
                return resp
        return _Resp(404, {})
    monkeypatch.setattr(app.requests, "get", fake_get)
    app._UPDATE_CACHE.clear()


def test_update_check_uses_this_repo_and_reports_newer_release(env, monkeypatch):
    app = env[0]
    seen = []
    def fake_get(url, **kwargs):
        seen.append(url)
        return _Resp(200, {"tag_name": "v9.0.0", "html_url": "https://example/rel", "body": "notes",
                           "published_at": "2026-01-01T00:00:00Z"})
    monkeypatch.setattr(app.requests, "get", fake_get)
    app._UPDATE_CACHE.clear()
    r = app.app.test_client().get("/api/check-updates").json
    assert "rcodehub/template-janitor" in seen[0]
    assert r["update_available"] is True and r["latest_version"] == "9.0.0"


def test_update_check_without_any_release_is_not_an_error(env, monkeypatch):
    app = env[0]
    _mock_github(monkeypatch, app, {"/releases/latest": _Resp(404, {}), "/tags": _Resp(200, [])})
    r = app.app.test_client().get("/api/check-updates")
    assert r.status_code == 200
    assert r.json["update_available"] is False and "No releases" in r.json["message"]


def test_update_check_falls_back_to_tags_and_handles_errors(env, monkeypatch):
    app = env[0]
    _mock_github(monkeypatch, app, {"/releases/latest": _Resp(404, {}),
                                    "/tags": _Resp(200, [{"name": "v1.5.0"}, {"name": "v9.1.0"}, {"name": "nightly"}])})
    r = app.app.test_client().get("/api/check-updates").json
    assert r["update_available"] is True and r["latest_version"] == "9.1.0"
    def boom(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(app.requests, "get", boom)
    app._UPDATE_CACHE.clear()
    resp = app.app.test_client().get("/api/check-updates")
    assert resp.status_code == 502 and "error" in resp.json


# ---------------------------------------------------------------- backup permissions
def _modes(path):
    out = []
    for dirpath, dirnames, filenames in os.walk(path):
        out += [os.stat(os.path.join(dirpath, n)).st_mode & 0o777 for n in dirnames + filenames]
    return out


def test_backups_are_world_readable_and_writable_by_default(client, env):
    bak = env[2]
    os.chmod(env[1] / "my-plex.xml", 0o600)  # source file is private; the backup copy must still be open
    client.post("/api/backups", json={"name": "perm1"}, headers=H)
    client.delete("/api/templates/my-plex.xml?force=true", headers=H)
    modes = _modes(bak)
    assert modes and all(m & 0o666 == 0o666 for m in modes)
    assert os.stat(bak).st_mode & 0o777 == 0o777


def test_world_access_can_be_disabled(env, monkeypatch):
    app, _, bak, _ = env
    monkeypatch.setattr(app, "BACKUP_WORLD_ACCESS", False)
    f = bak / "x.txt"
    f.write_text("x")
    os.chmod(f, 0o600)
    app.relax_permissions(str(bak))
    assert os.stat(f).st_mode & 0o777 == 0o600


# ---------------------------------------------------------------- DISABLE_AUTH opt-out
def test_auth_status_reports_login_required_by_default(client):
    assert client.get("/api/auth-status").json == {"auth_required": True}


def test_disable_auth_skips_login_and_creates_no_key(noauth_client):
    c, app, cfg = noauth_client
    assert c.get("/api/auth-status").json == {"auth_required": False}
    assert c.get("/api/stats").status_code == 200            # no X-API-Key needed
    assert c.get("/api/templates").status_code == 200
    assert not (cfg / "api_key").exists()


def test_disable_auth_blocks_dns_rebinding_hosts(noauth_client):
    c, app, _ = noauth_client
    for host in ("tower:8889", "192.168.1.50:8889", "localhost:8889", "tower.local:8889", "[::1]:8889"):
        assert c.get("/api/stats", headers={"Host": host}).status_code == 200, host
    for host in ("evil.example.com", "8.8.8.8:8889", "attacker.io:8889"):
        assert c.get("/api/stats", headers={"Host": host}).status_code == 403, host


def test_disable_auth_allowed_hosts_env(noauth_client, monkeypatch):
    c, app, _ = noauth_client
    app._EXTRA_HOSTS.add("unraid.example.com")
    assert c.get("/api/stats", headers={"Host": "unraid.example.com"}).status_code == 200


def test_disable_auth_blocks_cross_site_state_changes(noauth_client):
    c, app, _ = noauth_client
    host = {"Host": "192.168.1.50:8889"}
    url = "/api/containers/plex/stop"
    # a website the user visits tries to stop a container through their browser
    assert c.post(url, headers={**host, "Origin": "http://evil.example"}).status_code == 403
    assert c.post(url, headers={**host, "Sec-Fetch-Site": "cross-site"}).status_code == 403
    # the app's own UI (same origin) and plain API clients (no browser headers) still work
    assert c.post(url, headers={**host, "Origin": "http://192.168.1.50:8889"}).status_code == 200
    assert c.post(url, headers={**host, "Sec-Fetch-Site": "same-origin"}).status_code == 200
    assert c.post(url, headers=host).status_code == 200


def test_enabled_auth_still_rejects_without_key(client):
    assert client.get("/api/stats").status_code == 401


def test_malformed_allowed_origins_does_not_crash_startup(tmp_path, monkeypatch):
    # Regression: an unreplaced Unraid placeholder like http://[IP]:8889 crashed the import
    import importlib, sys
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://[IP]:8889,http://tower:8889")
    monkeypatch.setenv("TEMPLATE_DIR", str(tmp_path)); monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path)); monkeypatch.setenv("API_KEY", "k")
    sys.modules.pop("app", None)
    import app
    assert "tower" in app._EXTRA_HOSTS
    sys.modules.pop("app", None)


def test_delete_refuses_templates_in_use_unless_forced(client, env):
    tpl = env[1]
    r = client.delete("/api/templates/my-plex.xml", headers=H)
    assert r.status_code == 409 and r.json["in_use"] is True
    assert (tpl / "my-plex.xml").exists()
    # unused templates delete normally, with a backup
    assert client.delete("/api/templates/my-oldapp.xml", headers=H).status_code == 200
    assert not (tpl / "my-oldapp.xml").exists()
    assert any((env[2] / "deleted-templates").glob("*my-oldapp.xml"))
    # explicit confirmation is required to remove one that is in use
    assert client.delete("/api/templates/my-plex.xml?force=true", headers=H).status_code == 200


def test_delete_refuses_when_docker_unreachable(env):
    app, tpl, *_ = env
    app.docker_client = None
    app.get_docker_client = lambda: None
    c = app.app.test_client()
    assert c.delete("/api/templates/my-plex.xml", headers=H).status_code == 503
    assert (tpl / "my-plex.xml").exists()


def test_deleted_templates_can_be_restored_without_timestamp(client, env):
    tpl = env[1]
    client.delete("/api/templates/my-oldapp.xml", headers=H)
    items = client.get("/api/deleted-templates", headers=H).json
    assert [i["filename"] for i in items] == ["my-oldapp.xml"]          # timestamp stripped
    assert items[0]["source"] == "delete" and items[0]["exists"] is False
    r = client.post("/api/deleted-templates/restore", json={"ids": [items[0]["id"]]}, headers=H).json
    assert r["restored"] == ["my-oldapp.xml"]
    assert "<Name>oldapp</Name>" in (tpl / "my-oldapp.xml").read_text()
    assert client.get("/api/deleted-templates", headers=H).json == []


def test_restore_from_bulk_cleanup_and_existing_name_conflict(client, env):
    tpl = env[1]
    client.post("/api/templates/cleanup", json={"dry_run": False}, headers=H)
    item = client.get("/api/deleted-templates", headers=H).json[0]
    assert item["id"].startswith("auto-cleanup/") and item["source"] == "cleanup"
    (tpl / "my-oldapp.xml").write_text("<Container><Name>newer</Name></Container>")
    r = client.post("/api/deleted-templates/restore", json={"ids": [item["id"]]}, headers=H).json
    assert r["skipped"][0]["reason"] == "exists" and "newer" in (tpl / "my-oldapp.xml").read_text()
    r = client.post("/api/deleted-templates/restore", json={"ids": [item["id"]], "overwrite": True}, headers=H).json
    assert r["restored"] == ["my-oldapp.xml"] and "oldapp" in (tpl / "my-oldapp.xml").read_text()
    assert any((env[2] / "edited-templates").glob("*my-oldapp.xml"))   # the replaced file was saved


def test_restore_rejects_bad_ids(client, env):
    for bad in (["../../etc/passwd"], ["deleted-templates/../../x.xml"], ["nope.xml"]):
        r = client.post("/api/deleted-templates/restore", json={"ids": bad}, headers=H).json
        assert r["restored"] == [] and r["skipped"][0]["reason"] == "not found"
    assert client.post("/api/deleted-templates/restore", json={"ids": []}, headers=H).status_code == 400
    assert client.get("/api/deleted-templates").status_code == 401


def test_fix_names_renames_to_my_name_xml(client, env):
    tpl = env[1]
    (tpl / "20261202-101130-my-lidarr.xml").write_text("<Container><Name>lidarr</Name></Container>")
    (tpl / "copy-of-prowlarr.xml").write_text("<Container><Name>prowlarr</Name></Container>")
    listed = {t["filename"]: t for t in client.get("/api/templates", headers=H).json}
    assert listed["20261202-101130-my-lidarr.xml"]["needs_rename"] is True
    assert listed["20261202-101130-my-lidarr.xml"]["proper_filename"] == "my-lidarr.xml"
    assert listed["my-plex.xml"]["needs_rename"] is False
    # default is a dry run
    plan = client.post("/api/templates/fix-names", json={}, headers=H).json
    assert plan["dry_run"] is True
    assert {"from": "20261202-101130-my-lidarr.xml", "to": "my-lidarr.xml"} in plan["renames"]
    assert (tpl / "20261202-101130-my-lidarr.xml").exists()
    done = client.post("/api/templates/fix-names", json={"dry_run": False}, headers=H).json
    assert {"from": "copy-of-prowlarr.xml", "to": "my-prowlarr.xml"} in done["renames"]
    assert (tpl / "my-lidarr.xml").exists() and (tpl / "my-prowlarr.xml").exists()
    assert not (tpl / "20261202-101130-my-lidarr.xml").exists()
    assert client.post("/api/templates/fix-names", json={"dry_run": False}, headers=H).json["count"] == 0
    # a subset can be requested
    (tpl / "x-lidarr2.xml").write_text("<Container><Name>other</Name></Container>")
    r = client.post("/api/templates/fix-names", json={"dry_run": False, "filenames": ["nope.xml"]}, headers=H).json
    assert r["count"] == 0 and (tpl / "x-lidarr2.xml").exists()


def test_fix_names_never_overwrites(client, env):
    tpl = env[1]
    (tpl / "old-plex.xml").write_text("<Container><Name>plex</Name></Container>")   # my-plex.xml exists
    r = client.post("/api/templates/fix-names", json={"dry_run": False}, headers=H).json
    assert r["skipped"] == [{"filename": "old-plex.xml", "proper_filename": "my-plex.xml", "reason": "exists"}]
    assert (tpl / "old-plex.xml").exists() and (tpl / "my-plex.xml").exists()


def test_index_busts_browser_cache_with_the_app_version(client):
    r = client.get("/")
    body = r.get_data(as_text=True)
    assert f"app.jsx?v={client.get('/api/version').json['version']}" in body
    assert "__VERSION__" not in body
    assert r.headers["Cache-Control"] == "no-cache"
    assert client.get("/static/app.jsx").headers["Cache-Control"] == "no-cache"


def test_remove_duplicates_keeps_the_properly_named_file(client, env):
    tpl = env[1]
    same = "<Container><Name>Adminer</Name></Container>"
    (tpl / "my-Adminer.xml").write_text(same)
    (tpl / "20261202-050421-my-Adminer.xml").write_text(same)
    (tpl / "20261201-000000-my-Mealie.xml").write_text("<Container><Name>Mealie</Name><A/></Container>")
    (tpl / "20261202-000000-my-Mealie.xml").write_text("<Container><Name>Mealie</Name><B/></Container>")
    os.utime(tpl / "20261201-000000-my-Mealie.xml", (1, 1))   # older
    listed = {t["filename"]: t for t in client.get("/api/templates", headers=H).json}
    assert listed["20261202-050421-my-Adminer.xml"]["duplicate_of"] == "my-Adminer.xml"
    assert listed["my-Adminer.xml"]["duplicate_of"] is None
    assert listed["20261201-000000-my-Mealie.xml"]["duplicate_of"] == "20261202-000000-my-Mealie.xml"  # newest kept
    assert listed["my-plex.xml"]["duplicate_of"] is None

    plan = client.post("/api/templates/duplicates", json={}, headers=H).json       # dry run by default
    assert plan["dry_run"] is True and plan["count"] == 2
    by = {d["filename"]: d for d in plan["duplicates"]}
    assert by["20261202-050421-my-Adminer.xml"]["identical"] is True
    assert by["20261201-000000-my-Mealie.xml"]["identical"] is False
    assert by["20261202-050421-my-Adminer.xml"]["diff"] == []
    diff = by["20261201-000000-my-Mealie.xml"]["diff"]
    assert any(l.startswith("-") and "<B/>" in l for l in diff) and any(l.startswith("+") and "<A/>" in l for l in diff)
    assert (tpl / "20261202-050421-my-Adminer.xml").exists()

    only = client.post("/api/templates/duplicates", json={"dry_run": False, "filenames": ["nope.xml"]}, headers=H).json
    assert only["removed"] == [] and (tpl / "20261202-050421-my-Adminer.xml").exists()   # only the chosen ones go
    done = client.post("/api/templates/duplicates", json={"dry_run": False}, headers=H).json
    assert sorted(done["removed"]) == ["20261201-000000-my-Mealie.xml", "20261202-050421-my-Adminer.xml"]
    assert (tpl / "my-Adminer.xml").exists() and (tpl / "20261202-000000-my-Mealie.xml").exists()
    assert not (tpl / "20261202-050421-my-Adminer.xml").exists()
    # removed copies are restorable from the Deleted tab
    names = [d["filename"] for d in client.get("/api/deleted-templates", headers=H).json]
    assert "20261202-050421-my-Adminer.xml" in names
    assert client.post("/api/templates/duplicates", json={"dry_run": False}, headers=H).json["count"] == 0


def test_delete_container_needs_key(client):
    assert client.delete("/api/containers/plex").status_code == 401


def test_delete_running_container_requires_force(client):
    from conftest import FakeContainer
    FakeContainer.removed.clear()
    r = client.delete("/api/containers/plex", headers=H)  # the fake container is running
    assert r.status_code == 409 and FakeContainer.removed == []
    r = client.delete("/api/containers/plex?force=true", headers=H)
    assert r.status_code == 200 and FakeContainer.removed == [("plex", True)]


def test_delete_container_rejects_bad_name(client):
    assert client.delete("/api/containers/..%2Fetc", headers=H).status_code in (400, 404)


def test_delete_container_refuses_own_container(client, monkeypatch):
    from conftest import FakeContainer
    FakeContainer.removed.clear()
    monkeypatch.setenv("HOSTNAME", "x" * 12)  # the fake containers' id
    r = client.delete("/api/containers/plex?force=true", headers=H)
    assert r.status_code == 409 and FakeContainer.removed == []


# ---- plugins tab: removed .plg files, leftovers, folders a removed plugin points at ------------
PLG = ('<?xml version="1.0"?><!DOCTYPE PLUGIN [<!ENTITY name "{n}"><!ENTITY version "2026.01.01">]>'
       '<PLUGIN name="&name;" author="someone" version="&version;" support="https://example.com/t">'
       '<FILE Run="/bin/bash"><INLINE>DATA="/boot/config/plugins/&name;"\n{extra}</INLINE></FILE></PLUGIN>')


@pytest.fixture()
def flash(env, tmp_path):
    app = env[0]
    root = tmp_path / "flash"
    for d in ("plugins", "plugins-removed", "plugins-error", "borg-backup/secrets", "shared-data",
              "plugins/keep", "plugins/gone", "plugins/dynamix", "plugins/mystery", "plugins/disklocation"):
        (root / d).mkdir(parents=True)
    app.FLASH_CONFIG_DIR = str(root)
    (root / "plugins" / "keep.plg").write_text(PLG.format(n="keep", extra="/boot/config/shared-data"))
    (root / "plugins" / "disklocation-master.plg").write_text(PLG.format(n="disklocation-master", extra="/boot/config/plugins/disklocation"))
    (root / "plugins-removed" / "gone.plg").write_text(PLG.format(n="gone", extra="/boot/config/ssh"))
    (root / "plugins-removed" / "keep.plg").write_text(PLG.format(n="keep", extra=""))  # old copy of an installed one
    (root / "plugins-removed" / "borg-backup-ui.plg").write_text(
        PLG.format(n="borg-backup-ui", extra='BORG_BASE="/boot/config/borg-backup"\n/boot/config/shared-data'))
    (root / "plugins-error" / "broken.plg").write_text(PLG.format(n="broken", extra=""))
    (root / "plugins" / "gone" / "settings.cfg").write_text("x=1")
    (root / "borg-backup" / "secrets" / "key").write_text("secret")
    app.docker_client = FakeDocker([])
    return app.app.test_client(), root, env[2]


def _items(*pairs):
    return [{"kind": k, "name": n} for k, n in pairs]


def test_plugins_listing(flash):
    c, root, _ = flash
    d = c.get("/api/plugins", headers=H).json
    assert d["available"] is True
    assert sorted(p["name"] for p in d["installed"]) == ["disklocation-master", "keep"]
    assert d["installed"][0]["version"] == "2026.01.01"
    assert {r["name"]: r["reinstalled"] for r in d["removed"]} == {"borg-backup-ui.plg": False, "gone.plg": False, "keep.plg": True}
    assert [e["name"] for e in d["errors"]] == ["broken.plg"]
    assert [l["name"] for l in d["leftovers"]] == ["gone"]
    # the removed borg plugin keeps its data outside plugins/; ssh is protected and shared-data is
    # used by an installed plugin, so only borg-backup is offered
    assert [r["name"] for r in d["related"]] == ["borg-backup"] and d["related"][0]["because"] == "borg-backup-ui.plg"
    # dynamix is Unraid's own, disklocation is used by an installed plugin, mystery is unexplained
    assert [u["name"] for u in d["unknown"]] == ["mystery"]
    assert "modified" in d["unknown"][0] and "files" in d["unknown"][0]


def test_plugins_not_mounted(env):
    app = env[0]
    app.FLASH_CONFIG_DIR = "/nonexistent"
    assert app.app.test_client().get("/api/plugins", headers=H).json["available"] is False


def test_plugin_delete_safe_items_and_restore(flash):
    c, root, _ = flash
    r = c.post("/api/plugins/delete", headers=H, json={"items": _items(
        ("removed", "gone.plg"), ("leftover", "gone"), ("error", "broken.plg"),
        ("leftover", "keep"), ("removed", "../x.plg"), ("leftover", "dynamix"))}).json
    assert sorted(r["deleted"]) == ["broken.plg", "gone", "gone.plg"]
    assert sorted(x["name"] for x in r["skipped"]) == ["../x.plg", "dynamix", "keep"]
    assert (root / "plugins" / "keep.plg").exists() and (root / "plugins" / "keep").exists()
    assert (root / "plugins" / "dynamix").exists()
    assert not (root / "plugins-removed" / "gone.plg").exists() and not (root / "plugins" / "gone").exists()
    ids = [d["id"] for d in c.get("/api/deleted-plugins", headers=H).json]
    assert len(ids) == 3
    assert c.post("/api/deleted-plugins/restore", headers=H, json={"ids": ids}).json["count"] == 3
    assert (root / "plugins-removed" / "gone.plg").exists() and (root / "plugins" / "gone" / "settings.cfg").exists()
    assert (root / "plugins-error" / "broken.plg").exists()


def test_plugin_review_items_need_confirmation(flash):
    c, root, _ = flash
    body = {"items": _items(("related", "borg-backup"), ("unknown", "mystery"))}
    r = c.post("/api/plugins/delete", headers=H, json=body).json
    assert r["deleted"] == [] and {x["reason"] for x in r["skipped"]} == {"needs confirmation"}
    assert (root / "borg-backup" / "secrets" / "key").exists()
    r = c.post("/api/plugins/delete", headers=H, json={**body, "confirmed_review": True}).json
    assert sorted(r["deleted"]) == ["borg-backup", "mystery"] and not (root / "borg-backup").exists()
    ids = [d["id"] for d in c.get("/api/deleted-plugins", headers=H).json]
    assert c.post("/api/deleted-plugins/restore", headers=H, json={"ids": ids}).json["count"] == 2
    assert (root / "borg-backup" / "secrets" / "key").exists()


def test_plugin_delete_never_offers_protected_or_arbitrary(flash):
    c, root, _ = flash
    r = c.post("/api/plugins/delete", headers=H, json={"confirmed_review": True, "items": _items(
        ("related", "ssh"), ("related", "shared-data"), ("unknown", "disklocation"), ("unknown", "dynamix"),
        ("related", "plugins"), ("related", "../etc"))}).json
    assert r["deleted"] == [] and (root / "plugins" / "dynamix").exists() and (root / "plugins" / "disklocation").exists()


def test_plugin_endpoints_need_key(flash):
    c, _, _ = flash
    assert c.get("/api/plugins").status_code == 401
    assert c.post("/api/plugins/delete", json={"items": []}).status_code == 401
