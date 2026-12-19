"""Batch 5 review, N6: xa doctor finds an xa block the way xa sync does.

A begin marker edited by hand (<!-- xa:shared:begin -->) still starts the block for xa sync
(sync._is_begin), so doctor must not say the file has no xa block.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from xa import doctor, fsutil, sync

from .helpers import make_link, make_skill, write


@pytest.fixture(autouse=True)
def bounded_ancestors(monkeypatch, tmp_path):
    """Keep doctor's CLAUDE.md ancestor walk inside tmp_path (never the real filesystem)."""
    real = doctor.ancestors
    monkeypatch.setattr(doctor, "ancestors", lambda path: [p for p in real(path) if fsutil.is_within(p, tmp_path)])


def good_project(project: Path) -> Path:
    write(project / "AGENTS.md", "# Rules\n")
    make_skill(project / ".agents" / "skills", "demo")
    make_link(project / ".claude" / "skills", project / ".agents" / "skills")
    write(project / ".gitignore", "/HANDOFF.md\n.claude/skills\n")
    return project


@pytest.mark.parametrize("begin", ["<!-- xa:shared:begin -->", "  <!-- xa:shared:begin (edited) -->"])
def test_doctor_sees_a_block_whose_begin_marker_was_edited_by_hand(home, project, run_xa, begin):
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    write(home / ".codex" / "AGENTS.md", f"# mine\n\n{begin}\nold\n{sync.END_MARKER}\n")
    _code, out, _ = run_xa("sync", "--only", "codex", "--dry-run")
    assert "would update" in out
    _code, out, _ = run_xa("doctor", project, "--json")
    about = [f["code"] for f in json.loads(out) if "~/.codex/AGENTS.md" in f["message"]]
    assert about == ["sync-out-of-date"]


def test_has_block_matches_the_begin_marker_rule_of_xa_sync():
    assert sync.has_block(f"x\n{sync.begin_line('~/a.md')}\ny\n{sync.END_MARKER}\n".encode())
    assert sync.has_block(b"\xef\xbb\xbf<!-- xa:shared:begin -->\r\n")
    assert not sync.has_block(b"<!-- xa:shared:begin\n")  # no closing -->
    assert not sync.has_block(b"# just text\n")
    assert not sync.has_block(None)
