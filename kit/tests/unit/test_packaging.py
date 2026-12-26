"""The wheel must ship every template file, including dot paths like .agents/, and the text of xa guide."""

from __future__ import annotations

import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[2]
TEMPLATES = KIT / "src" / "xa" / "templates" / "project"
FAKE_FILES = {
    ".agents/skills/x/SKILL.md": "---\nname: x\ndescription: d\n---\n",
    "HANDOFF.md": "---\nstatus: done\n---\n",
    ".gitignore": "/HANDOFF.md\n.claude/skills\n",
    ".github/instructions/a.instructions.md": "x\n",
    "AGENTS.md": "# Rules\n",
}
# The templates xa init copies; the handoff format lives in the handoff skill.
REAL_TEMPLATES = ("AGENTS.md", ".agents/skills/handoff/SKILL.md", ".agents/skills/resume/SKILL.md")

needs_uv = pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")


def build(project_dir: Path, out_dir: Path, kind: str, pattern: str) -> Path:
    result = subprocess.run(
        ["uv", "build", f"--{kind}", "--out-dir", str(out_dir), str(project_dir)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    built = list(out_dir.glob(pattern))
    assert len(built) == 1
    return built[0]


def build_wheel(project_dir: Path, out_dir: Path) -> zipfile.ZipFile:
    return zipfile.ZipFile(build(project_dir, out_dir, "wheel", "*.whl"))


@needs_uv
def test_wheel_keeps_dot_paths_in_templates(tmp_path):
    copy = tmp_path / "kit"
    copy.mkdir()
    shutil.copy2(KIT / "pyproject.toml", copy / "pyproject.toml")
    shutil.copy2(KIT / "README.md", copy / "README.md")
    package = copy / "src" / "xa"
    package.mkdir(parents=True)
    for module in (KIT / "src" / "xa").glob("*.py"):
        shutil.copy2(module, package / module.name)
    # A .gitignore above the project must not filter what ships.
    (tmp_path / ".gitignore").write_text(".agents/\n.github/\n.gitignore\n", encoding="utf-8")
    for rel, text in FAKE_FILES.items():
        path = package / "templates" / "project" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    names = set(build_wheel(copy, tmp_path / "dist").namelist())
    for rel in FAKE_FILES:
        assert f"xa/templates/project/{rel}" in names
    assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)


@needs_uv
def test_wheel_contains_every_real_template_file(tmp_path):
    files = sorted(p.relative_to(TEMPLATES).as_posix() for p in TEMPLATES.rglob("*") if p.is_file())
    assert set(REAL_TEMPLATES) <= set(files)
    names = set(build_wheel(KIT, tmp_path / "dist").namelist())
    for rel in REAL_TEMPLATES:
        assert f"xa/templates/project/{rel}" in names
    missing = [rel for rel in files if f"xa/templates/project/{rel}" not in names]
    assert missing == []


@needs_uv
def test_wheel_and_sdist_contain_the_guide(tmp_path):
    guide = (KIT / "src" / "xa" / "templates" / "guide.md").read_bytes()
    assert build_wheel(KIT, tmp_path / "wheel").read("xa/templates/guide.md") == guide
    with tarfile.open(build(KIT, tmp_path / "sdist", "sdist", "*.tar.gz")) as sdist:
        packed = [sdist.extractfile(m) for m in sdist.getmembers() if m.name.endswith("/src/xa/templates/guide.md")]
        assert [file.read() for file in packed] == [guide]
