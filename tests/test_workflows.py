"""Supply-chain guard: trivy-action must be pinned to a full commit SHA, never a tag.

Its tags were rewritten to malware in March 2026, so a tag reference (or a branch) is not acceptable.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = glob.glob(os.path.join(ROOT, ".github", "workflows", "*.y*ml"))
USES = re.compile(r"uses:\s*aquasecurity/trivy-action(?:/[\w./-]*)?@(\S+)")


def test_workflows_exist():
    assert WORKFLOWS


def test_trivy_action_is_pinned_to_a_full_sha():
    found = []
    for path in WORKFLOWS:
        for ref in USES.findall(open(path, encoding="utf-8").read()):
            found.append((os.path.basename(path), ref))
            assert re.fullmatch(r"[0-9a-f]{40}", ref), f"{path}: trivy-action must use a 40-character commit SHA, not {ref!r}"
    assert found, "the publish workflow should scan the image with trivy-action"


def test_scan_job_has_no_secrets_and_least_privilege():
    text = open(os.path.join(ROOT, ".github", "workflows", "publish.yml"), encoding="utf-8").read()
    scan = text[text.index("\n  scan:"):]
    assert "secrets." not in scan
    assert "contents: read" in scan and "security-events: write" in scan
    assert "needs: publish" in scan and "github.event_name != 'pull_request'" in scan
    image_ref = scan.split("echo \"IMAGE=")[1].split("\n")[0]
    assert "@${DIGEST}" in image_ref and ":latest" not in image_ref
