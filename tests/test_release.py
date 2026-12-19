import importlib.util
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("release", os.path.join(ROOT, ".github", "scripts", "release.py"))
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_next_version():
    assert release.next_version("", "1.5.5") == "1.5.5"            # first release keeps the code's version
    assert release.next_version("v1.5.5", "1.5.5") == "1.5.6"
    assert release.next_version("v1.5.9", "x", "minor") == "1.6.0"
    assert release.next_version("v1.5.9", "x", "major") == "2.0.0"
    assert release.next_version("v1.9.10", "x") == "1.9.11"        # numeric, not text, ordering


def test_classify_commit_messages():
    g = release.classify(["feat: add restore", "fix(ui): select all", "docs: update readme",
                          "chore(release): v1.5.6 [skip ci]", "chore: release 1.5.5; document x", "Bump flask from 3.1.3 to 3.1.4", "feat: add restore"])
    assert g["Added"] == ["Add restore"]
    assert g["Fixed"] == ["Select all"]
    assert g["Changed"] == ["Update readme", "Bump flask from 3.1.3 to 3.1.4"]


def test_apply_updates_all_version_files(tmp_path, monkeypatch):
    for f in ("app.py", "package.json", "readme.md", "CHANGELOG.md", "templates/template-janitor.xml"):
        os.makedirs((tmp_path / f).parent, exist_ok=True)
        shutil.copy(os.path.join(ROOT, f), tmp_path / f)
    monkeypatch.setattr(release, "ROOT", str(tmp_path))
    groups = release.classify(["feat: new thing", "fix: broken thing"])
    release.apply("9.9.9", "2030-01-02", groups)
    assert '__version__ = "9.9.9"' in (tmp_path / "app.py").read_text()
    assert "__version_info__ = (9, 9, 9)" in (tmp_path / "app.py").read_text()
    assert '"version": "9.9.9"' in (tmp_path / "package.json").read_text()
    assert "badge/version-9.9.9-blue" in (tmp_path / "readme.md").read_text()
    log = (tmp_path / "CHANGELOG.md").read_text()
    assert log.index("## [9.9.9] - 2030-01-02") < log.index("## [1.5.5]")
    assert "- New thing" in log and "- Broken thing" in log
    xml = (tmp_path / "templates/template-janitor.xml").read_text()
    assert xml.index("[b]9.9.9[/b]") < xml.index("[b]1.5.")  # newest first; the template keeps only the newest few entries
    import xml.etree.ElementTree as ET
    ET.parse(tmp_path / "templates/template-janitor.xml")           # still valid XML


def test_angle_brackets_in_commit_subjects_keep_the_template_valid(tmp_path, monkeypatch):
    import xml.etree.ElementTree as ET
    for f in ("app.py", "package.json", "readme.md", "CHANGELOG.md", "templates/template-janitor.xml"):
        os.makedirs((tmp_path / f).parent, exist_ok=True)
        shutil.copy(os.path.join(ROOT, f), tmp_path / f)
    monkeypatch.setattr(release, "ROOT", str(tmp_path))
    groups = release.classify(["feat: rename files to my-<Name>.xml & more", "1.5.5", "chore: release 1.5.5"])
    assert groups == {"Added": ["Rename files to my-&lt;Name&gt;.xml &amp; more"], "Fixed": [], "Changed": []}
    release.apply("9.9.9", "2030-01-02", groups)
    ET.parse(tmp_path / "templates/template-janitor.xml")
    release.apply("9.9.10", "2030-01-03", groups)                     # idempotent escaping, no double-escape
    xml = (tmp_path / "templates/template-janitor.xml").read_text()
    assert "&amp;amp;" not in xml and "&lt;Name&gt;" in xml
