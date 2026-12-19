"""Batch 5 review, N4 and N7: names that differ only in case.

- N4: xa skills status says that share and link refuse a case clash, and hides the link hint, only
  when they really do: both decide with one function (skills._case_problem).
- N7: names are compared as Windows and macOS compare the ASCII letters: A to Z only. casefold()
  also joins U+017F (long s) with s, which Windows keeps apart (tested), and ß with ss.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from xa import doctor, fsutil, report

from .helpers import make_skill, skill_text, write


@pytest.fixture(autouse=True)
def bounded_ancestors(monkeypatch, tmp_path):
    """Keep doctor's CLAUDE.md ancestor walk inside tmp_path (never the real filesystem)."""
    real = doctor.ancestors
    monkeypatch.setattr(doctor, "ancestors", lambda path: [p for p in real(path) if fsutil.is_within(p, tmp_path)])


def claude(home: Path) -> Path:
    return home / ".claude" / "skills"


def agents(home: Path) -> Path:
    return home / ".agents" / "skills"


def status(run_xa) -> dict:
    _code, out, _ = run_xa("skills", "status", "--json")
    return json.loads(out)


def find(data: dict, code: str) -> dict:
    return next(f for f in data["findings"] if f["code"] == code)


def codes(findings: list[dict]) -> list[str]:
    return [f["code"] for f in findings]


# --- N4 ------------------------------------------------------------------------------------------------


def test_a_case_clash_that_link_accepts_is_not_called_a_refusal(home, run_xa):
    # ~/.codex/skills/demo and ~/.agents/skills/Demo: `xa skills link Demo` works.
    make_skill(home / ".codex" / "skills", "demo")
    make_skill(agents(home), "Demo", body=skill_text("Demo"))
    data = status(run_xa)
    case = find(data, "skill-name-case")
    assert "Windows and macOS" in case["message"] and "refuse" not in case["message"]
    hint = find(data, "skill-not-in-claude")
    assert "`xa skills link Demo`" in hint["fix"]
    assert run_xa("skills", "link", "Demo", "--dry-run")[0] == 0


def test_a_case_clash_that_share_and_link_refuse_is_called_one(home, run_xa):
    make_skill(agents(home), "Demo", body=skill_text("Demo"))
    make_skill(claude(home), "demo")
    data = status(run_xa)
    assert "refuse them" in find(data, "skill-name-case")["message"]
    assert "skill-not-in-claude" not in codes(data["findings"])
    assert run_xa("skills", "link", "Demo", "--dry-run")[0] == 2
    assert run_xa("skills", "share", "demo", "--dry-run")[0] == 2


def test_the_link_hint_is_hidden_when_link_would_refuse_even_without_a_skill_clash(home, run_xa):
    # ~/.claude/skills/demo is a folder without SKILL.md: not a skill, but link still refuses Demo.
    make_skill(agents(home), "Demo", body=skill_text("Demo"))
    (claude(home) / "demo").mkdir(parents=True)
    data = status(run_xa)
    assert "skill-not-in-claude" not in codes(data["findings"])
    assert run_xa("skills", "link", "Demo", "--dry-run")[0] == 2


# --- N7 ------------------------------------------------------------------------------------------------


def test_spelling_findings_compare_only_the_ascii_letters(tmp_path):
    lone = tmp_path / "lone"
    write(lone / "AGENT\u017f.md", "# Rules\n")
    assert report.spelling_findings("agents-md-case", lone, "", "AGENTS.md", "the tools do not read it") == []
    plain = tmp_path / "plain"
    write(plain / "agents.md", "# Rules\n")
    found = report.spelling_findings("agents-md-case", plain, "", "AGENTS.md", "the tools do not read it")
    assert [f.code for f in found] == ["agents-md-case"]


def test_ascii_lower_lowers_a_to_z_only():
    assert report.ascii_lower("SKILL.md") == "skill.md"
    assert report.ascii_lower("\u017f\u00c9\u00df") == "\u017f\u00c9\u00df"


def test_doctor_does_not_take_a_long_s_for_a_case_variant(home, project, run_xa):
    write(project / "AGENT\u017f.md", "# Rules\n")
    _code, out, _ = run_xa("doctor", project, "--json", "--no-global")
    found = codes(json.loads(out))
    assert "agents-md-missing" in found and "agents-md-case" not in found


def test_skill_names_that_differ_beyond_ascii_case_do_not_clash(home, run_xa):
    make_skill(agents(home), "\u017ftrange", body=skill_text("\u017ftrange"))
    make_skill(claude(home), "Strange", body=skill_text("Strange"))
    data = status(run_xa)
    assert "skill-name-case" not in codes(data["findings"])
    assert run_xa("skills", "link", "\u017ftrange", "--dry-run")[0] == 0


def test_a_skill_md_spelled_beyond_ascii_case_is_not_a_case_variant(home, run_xa):
    write(agents(home) / "demo" / "\u017fKILL.md", skill_text("demo"))
    data = status(run_xa)
    assert "skill-md-case" not in codes(data["findings"])
    code, _, err = run_xa("skills", "link", "demo")
    assert code == 2 and "Rename" not in err


def test_project_skill_folders_that_differ_beyond_ascii_case_do_not_clash(home, project, run_xa):
    root = project / ".agents" / "skills"
    make_skill(root, "\u017ftrange", body=skill_text("\u017ftrange"))
    make_skill(root, "Strange", body=skill_text("Strange"))
    _code, out, _ = run_xa("doctor", project, "--json", "--no-global")
    assert "skill-name-case" not in codes(json.loads(out))
