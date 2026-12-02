"""Release helper used by .github/workflows/publish.yml.

  python3 .github/scripts/release.py [--bump patch|minor|major]

Works out the next version (latest v* tag + bump; the very first release uses the version
already in app.py), then writes it to app.py, package.json and the readme badge, adds a
summarized entry to CHANGELOG.md from the commit messages since the last tag, and prepends
the same summary to <Changes> in the Unraid template. Prints VERSION=<x.y.z> and
PREVIOUS=<tag or empty> for the workflow.
"""
import argparse
import datetime
import html
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GROUPS = [("Added", ("feat",)), ("Fixed", ("fix", "security")),
          ("Changed", ("perf", "refactor", "change", "chore", "ci", "build", "docs", "test", "style"))]
MAX_TEMPLATE_ENTRIES = 6


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()


def parse(v):
    return tuple(int(x) for x in v.lstrip("v").split("."))


def next_version(last_tag, current, bump="patch"):
    if not last_tag:
        return current  # first release: the version already in the code
    major, minor, patch = parse(last_tag)
    if bump == "major":
        return f"{major + 1}.0.0"
    if bump == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def classify(subjects):
    """{'Added': [...], 'Fixed': [...], 'Changed': [...]} from commit subjects."""
    out = {name: [] for name, _ in GROUPS}
    for subject in subjects:
        subject = html.escape(subject, quote=False)
        if re.match(r"^(chore(\(release\))?:\s*(release|v?\d)|v?\d+\.\d+(\.\d+)?$)", subject, re.I):
            continue  # release/version commits are not changes
        m = re.match(r"^(\w+)(\([^)]*\))?!?:\s*(.+)$", subject)
        kind, text = (m.group(1).lower(), m.group(3)) if m else ("change", subject)
        text = text[0].upper() + text[1:] if text else text
        for name, kinds in GROUPS:
            if kind in kinds:
                if text not in out[name]:
                    out[name].append(text)
                break
        else:
            if text not in out["Changed"]:
                out["Changed"].append(text)
    return out


def changelog_entry(version, date, groups):
    lines = [f"## [{version}] - {date}", ""]
    empty = True
    for name, _ in GROUPS:
        if groups[name]:
            empty = False
            lines.append(f"### {name}")
            lines += [f"- {t}" for t in groups[name]]
            lines.append("")
    if empty:
        lines += ["- Maintenance release.", ""]
    return "\n".join(lines) + "\n"


def template_entry(version, groups):
    items = [t for name, _ in GROUPS for t in groups[name]] or ["Maintenance release."]
    return f"[b]{version}[/b][br]" + "".join(f"- {t}[br]" for t in items).removesuffix("[br]")


def sub_file(path, pattern, repl, count=1, flags=0):
    p = os.path.join(ROOT, path)
    s = open(p, encoding="utf-8", newline="").read()
    new, n = re.subn(pattern, repl, s, count=count, flags=flags)
    if n == 0:
        raise SystemExit(f"release.py: pattern not found in {path}: {pattern}")
    open(p, "w", encoding="utf-8", newline="").write(new)


def apply(version, date, groups, write_changelog=True):
    sub_file("app.py", r'^__version__ = ".*"', f'__version__ = "{version}"', flags=re.M)
    sub_file("app.py", r"^__version_info__ = \(.*\)", f"__version_info__ = ({', '.join(version.split('.'))})", flags=re.M)
    sub_file("package.json", r'"version": ".*?"', f'"version": "{version}"')
    sub_file("readme.md", r"badge/version-[0-9.]+-blue", f"badge/version-{version}-blue")

    cl = os.path.join(ROOT, "CHANGELOG.md")
    text = open(cl, encoding="utf-8", newline="").read().replace("\r\n", "\n")
    if f"## [{version}]" not in text and write_changelog:
        text = re.sub(r"(?m)^## \[", lambda m: changelog_entry(version, date, groups) + "## [", text, count=1)
        open(cl, "w", encoding="utf-8", newline="").write(text)

    tp = os.path.join(ROOT, "templates", "template-janitor.xml")
    t = open(tp, encoding="utf-8", newline="").read()
    m = re.search(r"<Changes>(.*?)</Changes>", t, re.S)
    body = m.group(1)
    if f"[b]{version}" not in body and write_changelog:
        entries = [e for e in re.split(r"(?:\[br\]){2}(?=\[b\])", body) if e.strip()]
        body = "[br][br]".join(([template_entry(version, groups)] + entries)[:MAX_TEMPLATE_ENTRIES])
    # <Changes> is plain text with [b]/[br] markers: any < > & must be escaped or the XML breaks
    body = html.escape(html.unescape(body), quote=False)
    t = t[:m.start(1)] + body + t[m.end(1):]
    ET.fromstring(t.encode("utf-8"))  # fail here, before anything is committed, if the template is invalid
    open(tp, "w", encoding="utf-8", newline="").write(t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bump", default="patch", choices=["patch", "minor", "major"])
    args = ap.parse_args()
    tags = [t for t in git("tag", "--list", "v[0-9]*.[0-9]*.[0-9]*").split() if t]
    last = max(tags, key=parse) if tags else ""
    current = re.search(r'^__version__ = "(.*)"', open(os.path.join(ROOT, "app.py")).read(), re.M).group(1)
    version = next_version(last, current, args.bump)
    rng = f"{last}..HEAD" if last else "HEAD"
    subjects = [s for s in git("log", rng, "--no-merges", "--format=%s").splitlines() if s.strip()]
    date = datetime.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    # The first release already has a hand-written changelog entry; later ones are generated
    apply(version, date, classify(subjects), write_changelog=bool(last))
    print(f"VERSION={version}")
    print(f"PREVIOUS={last}")


if __name__ == "__main__":
    sys.exit(main())
