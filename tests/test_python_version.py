"""One Python version, one set of pins.

The scheduler broke for two weeks in December 2026: a grouped Dependabot
bump pinned numpy 2.5 (which needs Python >= 3.12) while every workflow still
hard-coded 3.11. These checks keep the version in one file (.python-version)
and keep requirements-ci.txt, the subset CI installs, from drifting away
from requirements.txt, the list the scheduler installs.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def _version() -> str:
    return (ROOT / ".python-version").read_text().strip()


def _pins(path: Path) -> dict:
    """Package name (lower-case, extras dropped) -> its specifier text."""
    pins = {}
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*(.*)$", line)
        assert m, f"unreadable requirement line in {path.name}: {raw!r}"
        pins[m.group(1).lower().replace("_", "-")] = m.group(3).replace(" ", "")
    return pins


def test_python_version_file_names_a_minor_version():
    assert re.fullmatch(r"3\.\d+", _version())


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_every_workflow_reads_the_version_file(workflow):
    text = workflow.read_text()
    if "actions/setup-python" not in text:
        pytest.skip("no Python in this workflow")
    assert "python-version:" not in text, (
        f"{workflow.name} hard-codes a Python version; use "
        'python-version-file: ".python-version" so one file sets it everywhere')
    assert text.count('python-version-file: ".python-version"') == text.count("actions/setup-python")


def test_the_docker_image_runs_the_same_python():
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert re.search(rf"^FROM python:{re.escape(_version())}-slim\b", dockerfile, re.M)


def test_ci_pins_match_the_runtime_pins():
    runtime = _pins(ROOT / "requirements.txt")
    ci = _pins(ROOT / "requirements-ci.txt")
    # httpx is TestClient's transport, CI-only by design.
    shared = sorted(set(ci) & set(runtime))
    assert shared, "requirements-ci.txt shares no package with requirements.txt"
    drift = {name: (ci[name], runtime[name]) for name in shared if ci[name] != runtime[name]}
    assert not drift, f"requirements-ci.txt pins differ from requirements.txt: {drift}"


def test_inline_workflow_pins_match_the_runtime_pins():
    """A workflow that installs packages by name must pin what requirements.txt pins."""
    runtime = _pins(ROOT / "requirements.txt")
    for workflow in WORKFLOWS:
        for name, spec in re.findall(r'pip install[^\n]*?"([A-Za-z0-9_.\-]+)(==[^"]+)"', workflow.read_text()):
            key = name.lower().replace("_", "-")
            if key in runtime:
                assert runtime[key] == spec, f"{workflow.name} pins {name}{spec}; requirements.txt has {runtime[key]}"
