from __future__ import annotations

import codecs
import os
import stat
from pathlib import Path

import pytest

from xa import fsutil, sync
from xa.homes import UserDirs

from .helpers import (
    NETWORK_PATHS,
    guard_network,
    make_link,
    symlinks_supported,
    treat_as_share,
    tree_snapshot,
    write,
)

SOURCE = "# Shared rules\n\nUse small commits.\n"
SRC_DISPLAY = "~/.agents/instructions/shared.md"
HEADER = f"<!-- xa:generated source={SRC_DISPLAY} — edit the source, then run: xa sync -->"
BEGIN = f"<!-- xa:shared:begin (generated from {SRC_DISPLAY}; edit the source, then run: xa sync) -->"
END = "<!-- xa:shared:end -->"
BLOCK = f"{BEGIN}\n{SOURCE}{END}"


def paths(home: Path) -> dict[str, Path]:
    return {
        "claude": home / ".claude" / "rules" / "xa-shared.md",
        "codex": home / ".codex" / "AGENTS.md",
        "agy": home / ".gemini" / "config" / "AGENTS.md",
        "copilot": home / ".copilot" / "copilot-instructions.md",
    }


@pytest.fixture
def source(home) -> Path:
    return write(home / ".agents" / "instructions" / "shared.md", SOURCE)


def backups(home: Path) -> Path:
    return home / ".agents" / "xa" / "backups"


def only_backup_dir(home: Path) -> Path:
    dirs = list(backups(home).iterdir())
    assert len(dirs) == 1
    return dirs[0]


# --- creating ----------------------------------------------------------------------


def test_sync_creates_every_target(home, source, run_xa):
    code, out, _ = run_xa("sync")
    assert code == 0
    p = paths(home)
    assert p["claude"].read_text(encoding="utf-8") == f"{HEADER}\n\n{SOURCE}"
    for name in ("codex", "agy", "copilot"):
        assert p[name].read_text(encoding="utf-8") == BLOCK + "\n"
    assert "created" in out
    assert not backups(home).exists()


def test_sync_second_run_changes_nothing(home, source, run_xa):
    run_xa("sync")
    before = tree_snapshot(home)
    code, out, _ = run_xa("sync")
    assert code == 0
    assert tree_snapshot(home) == before
    assert "unchanged" in out
    assert not backups(home).exists()


def test_sync_normalizes_source_newlines_and_bom(home, run_xa):
    write(home / ".agents" / "instructions" / "shared.md", codecs.BOM_UTF8 + b"a\r\nb")
    assert run_xa("sync")[0] == 0
    assert paths(home)["codex"].read_bytes() == f"{BEGIN}\na\nb\n{END}\n".encode()


# --- source problems ---------------------------------------------------------------


def test_sync_missing_source_exits_2(home, run_xa):
    code, _, err = run_xa("sync")
    assert code == 2
    assert "~/.agents/instructions/shared.md" in err
    assert not (home / ".codex").exists()


def test_sync_source_with_frontmatter_exits_2(home, run_xa):
    write(home / ".agents" / "instructions" / "shared.md", "---\npaths: x\n---\nbody\n")
    code, _, err = run_xa("sync")
    assert code == 2
    assert "frontmatter" in err
    assert not (home / ".codex").exists()


def test_sync_source_containing_markers_exits_2(home, run_xa):
    write(home / ".agents" / "instructions" / "shared.md", f"x\n{END}\n")
    code, _, err = run_xa("sync")
    assert code == 2
    assert "marker" in err


def test_sync_source_not_utf8_exits_2(home, run_xa):
    write(home / ".agents" / "instructions" / "shared.md", b"\xff\xfe\x00bad")
    assert run_xa("sync")[0] == 2


@pytest.mark.parametrize("text", ["x\n@RTK.md\n", "x\nsee @[guide](docs/g.md)\n"])
def test_sync_refuses_reference_lines(home, run_xa, text):
    # Item 12 (decision 0002 point 4): the source must not contain @ imports.
    write(home / ".agents" / "instructions" / "shared.md", text)
    before = tree_snapshot(home)
    code, _, err = run_xa("sync")
    assert code == 2
    assert "line 2" in err
    assert tree_snapshot(home) == before


def test_sync_custom_source_outside_home_shows_absolute_path(home, tmp_path, run_xa):
    src = write(tmp_path / "notes" / "shared.md", "hello\n")
    assert run_xa("sync", "--source", src, "--only", "claude")[0] == 0
    first = paths(home)["claude"].read_text(encoding="utf-8").splitlines()[0]
    assert f"source={src.as_posix()} — " in first


# --- block mode --------------------------------------------------------------------


def test_block_is_appended_after_one_blank_line(home, source, run_xa):
    codex = write(paths(home)["codex"], "# Mine\nkeep me\n")
    assert run_xa("sync", "--only", "codex")[0] == 0
    assert codex.read_text(encoding="utf-8") == f"# Mine\nkeep me\n\n{BLOCK}\n"
    saved = only_backup_dir(home) / ".codex" / "AGENTS.md"
    assert saved.read_text(encoding="utf-8") == "# Mine\nkeep me\n"


def test_block_append_adds_missing_final_newline(home, source, run_xa):
    codex = write(paths(home)["codex"], "no newline")
    run_xa("sync", "--only", "codex")
    assert codex.read_text(encoding="utf-8") == f"no newline\n\n{BLOCK}\n"


def test_block_replacement_keeps_outside_bytes(home, source, run_xa):
    prefix = "before  \n\n\t# keep\n\n"
    suffix = "\nafter\n<!-- unrelated -->\n"
    codex = write(paths(home)["codex"], f"{prefix}{BEGIN}\nold text\n{END}{suffix}")
    assert run_xa("sync", "--only", "codex")[0] == 0
    assert codex.read_text(encoding="utf-8") == f"{prefix}{BLOCK}{suffix}"


def test_block_mode_preserves_crlf_and_bom(home, source, run_xa):
    original = codecs.BOM_UTF8 + b"# Mine\r\nline\r\n"
    codex = write(paths(home)["codex"], original)
    run_xa("sync", "--only", "codex")
    data = codex.read_bytes()
    assert data.startswith(original)
    assert data.count(b"\r\n") == data.count(b"\n")
    expected = original + b"\r\n" + (BLOCK + "\n").replace("\n", "\r\n").encode()
    assert data == expected


@pytest.mark.parametrize(
    "content",
    [
        f"x\n{BEGIN}\nonly begin\n",
        f"x\n{END}\n",
        f"{END}\n{BEGIN}\n",
        f"{BEGIN}\na\n{END}\n{BEGIN}\nb\n{END}\n",
    ],
)
def test_block_mode_refuses_broken_markers_but_continues(home, source, run_xa, content):
    codex = write(paths(home)["codex"], content)
    code, out, _ = run_xa("sync")
    assert code == 1
    assert codex.read_text(encoding="utf-8") == content
    assert "refused" in out
    assert paths(home)["agy"].exists()
    assert paths(home)["claude"].exists()


def test_block_mode_refuses_directory_target(home, source, run_xa):
    paths(home)["copilot"].mkdir(parents=True)
    code, out, _ = run_xa("sync", "--only", "copilot")
    assert code == 1
    assert "refused" in out


def test_block_mode_refuses_non_utf8_file(home, source, run_xa):
    codex = write(paths(home)["codex"], b"\xff\xfe\x00x")
    assert run_xa("sync", "--only", "codex")[0] == 1
    assert codex.read_bytes() == b"\xff\xfe\x00x"


# --- file mode ----------------------------------------------------------------------


def test_file_mode_refuses_user_owned_file(home, source, run_xa):
    claude = write(paths(home)["claude"], "# my own rules\n")
    code, out, _ = run_xa("sync")
    assert code == 1
    assert claude.read_text(encoding="utf-8") == "# my own rules\n"
    assert "refused" in out
    assert paths(home)["codex"].exists()


def test_file_mode_updates_generated_file_with_backup(home, source, run_xa):
    old = f"{HEADER}\n\nold\n"
    claude = write(paths(home)["claude"], old)
    assert run_xa("sync", "--only", "claude")[0] == 0
    assert claude.read_text(encoding="utf-8") == f"{HEADER}\n\n{SOURCE}"
    saved = only_backup_dir(home) / ".claude" / "rules" / "xa-shared.md"
    assert saved.read_text(encoding="utf-8") == old


def test_file_mode_keeps_crlf_of_existing_generated_file(home, source, run_xa):
    claude = write(paths(home)["claude"], f"{HEADER}\r\n\r\nold\r\n")
    run_xa("sync", "--only", "claude")
    assert claude.read_bytes() == f"{HEADER}\n\n{SOURCE}".replace("\n", "\r\n").encode()


# --- dry run / check / only ----------------------------------------------------------


def test_dry_run_prints_diff_and_writes_nothing(home, source, tmp_path, run_xa):
    write(paths(home)["codex"], "# Mine\n")
    before = tree_snapshot(tmp_path)
    code, out, _ = run_xa("sync", "--dry-run")
    assert code == 0
    assert tree_snapshot(tmp_path) == before
    assert "+++ b/~/.codex/AGENTS.md" in out
    assert f"+{END}" in out
    assert "--- /dev/null" in out
    assert not backups(home).exists()


def test_check_reports_out_of_date_then_clean(home, source, run_xa):
    code, _out, _ = run_xa("sync", "--check")
    assert code == 1
    assert not paths(home)["codex"].exists()
    run_xa("sync")
    assert run_xa("sync", "--check")[0] == 0
    write(home / ".agents" / "instructions" / "shared.md", "changed\n")
    assert run_xa("sync", "--check")[0] == 1


def test_check_counts_refused_targets_as_failures(home, source, run_xa):
    run_xa("sync")
    write(paths(home)["claude"], "# mine now\n")
    assert run_xa("sync", "--check")[0] == 1


def test_only_limits_targets(home, source, run_xa):
    assert run_xa("sync", "--only", "codex,agy")[0] == 0
    p = paths(home)
    assert p["codex"].exists() and p["agy"].exists()
    assert not p["claude"].exists() and not p["copilot"].exists()


@pytest.mark.parametrize("value", ["cursor", "", "codex,,nope"])
def test_only_rejects_unknown_names(home, source, run_xa, value):
    assert run_xa("sync", "--only", value)[0] == 2


# --- size warnings ------------------------------------------------------------------


def test_size_warnings_for_codex_and_agy(home, run_xa):
    write(home / ".agents" / "instructions" / "shared.md", "x" * 33000 + "\n")
    code, out, _ = run_xa("sync")
    assert code == 0
    assert "32 KiB" in out
    assert "24,000 bytes" in out


def test_no_size_warning_for_small_files(home, source, run_xa):
    out = run_xa("sync")[1]
    assert "KiB" not in out and "24,000" not in out


# --- remove --------------------------------------------------------------------------


def test_remove_undoes_sync_and_keeps_user_content(home, source, run_xa):
    original = b"# Mine\r\nkeep\r\n"
    codex = write(paths(home)["codex"], original)
    run_xa("sync")
    code, out, _ = run_xa("sync", "--remove")
    assert code == 0
    p = paths(home)
    assert not p["claude"].exists()
    assert codex.read_bytes() == original
    assert not p["agy"].exists()
    assert not p["copilot"].exists()
    assert "removed" in out or "deleted" in out
    saved = [d for d in backups(home).iterdir()]
    assert saved, "remove must back files up first"


def test_remove_works_without_source(home, run_xa):
    write(paths(home)["agy"], f"keep\n\n{BLOCK}\n")
    code, _, _ = run_xa("sync", "--remove", "--only", "agy")
    assert code == 0
    assert paths(home)["agy"].read_text(encoding="utf-8") == "keep\n"


def test_remove_refuses_user_owned_file_mode_target(home, run_xa):
    claude = write(paths(home)["claude"], "# mine\n")
    code, _out, _ = run_xa("sync", "--remove")
    assert code == 1
    assert claude.exists()


def test_remove_dry_run_and_check(home, source, tmp_path, run_xa):
    run_xa("sync")
    before = tree_snapshot(tmp_path)
    code, out, _ = run_xa("sync", "--remove", "--dry-run")
    assert code == 0
    assert tree_snapshot(tmp_path) == before
    assert "+++ /dev/null" in out
    assert run_xa("sync", "--remove", "--check")[0] == 1
    run_xa("sync", "--remove")
    assert run_xa("sync", "--remove", "--check")[0] == 0


def test_remove_when_nothing_is_there(home, run_xa):
    code, _out, _ = run_xa("sync", "--remove")
    assert code == 0


# --- programmatic API used by doctor -------------------------------------------------


def test_plan_sync_raises_source_missing(home):
    with pytest.raises(sync.SourceMissing):
        sync.plan_sync(home)


def test_plan_sync_reports_actions(home, source):
    plan = sync.plan_sync(home)
    assert [t.name for t in plan.targets] == ["claude", "codex", "agy", "copilot"]
    assert {t.action for t in plan.targets} == {"create"}


def test_sync_refuses_source_that_is_also_a_target(home, run_xa):
    codex = write(paths(home)["codex"], "# my codex rules\n")
    code, _, err = run_xa("sync", "--source", codex)
    assert code == 2
    assert "target" in err
    assert codex.read_text(encoding="utf-8") == "# my codex rules\n"


def test_remove_wording(home, source, run_xa):
    write(paths(home)["codex"], "keep\n")
    run_xa("sync", "--only", "codex")
    dry = run_xa("sync", "--remove", "--only", "codex", "--dry-run")[1]
    assert "~/.codex/AGENTS.md: would remove the xa block" in dry
    done = run_xa("sync", "--remove", "--only", "codex")[1]
    assert "~/.codex/AGENTS.md: removed the xa block (backup: ~/" in done


# --- review round 2 ---------------------------------------------------------------------


def test_sync_refuses_inline_imports_of_existing_files(home, run_xa):
    # Item 12: "@notes.md" inside a sentence is imported by Claude Code when the file exists.
    # Round 3, item 12: Claude reads it from ~/.claude/rules/xa-shared.md, so the path starts there.
    write(home / ".claude" / "rules" / "notes.md", "details\n")
    write(home / ".agents" / "instructions" / "shared.md", "Read @notes.md before you start.\n")
    code, _, err = run_xa("sync")
    assert code == 2
    assert "@notes.md (~/.claude/rules/notes.md exists" in err
    assert not (home / ".codex").exists()


def test_sync_allows_at_signs_that_are_not_imports(home, run_xa):
    folder = home / ".agents" / "instructions"
    write(home / ".claude" / "rules" / "notes.md", "details\n")
    text = "Mail a@b.com or ping @someone.\nUse `@notes.md` in Claude only.\n```\nsee @notes.md\n```\n"
    write(folder / "shared.md", text)
    assert run_xa("sync")[0] == 0


def test_sync_refuses_source_hard_linked_to_a_target(home, tmp_path, run_xa):
    # Item 7: compare real files, not path strings.
    codex = write(paths(home)["codex"], "# my codex rules\n")
    twin = tmp_path / "twin.md"
    os.link(codex, twin)
    code, _, err = run_xa("sync", "--source", twin)
    assert code == 2
    assert "codex target" in err
    assert codex.read_text(encoding="utf-8") == "# my codex rules\n"


def test_sync_refuses_source_reached_through_a_folder_link(home, tmp_path, run_xa):
    codex = write(paths(home)["codex"], "# my codex rules\n")
    alias = make_link(tmp_path / "alias", codex.parent)
    code, _, _err = run_xa("sync", "--source", alias / "AGENTS.md")
    assert code == 2
    assert codex.read_text(encoding="utf-8") == "# my codex rules\n"


def test_sync_target_failure_is_reported_and_others_continue(home, source, run_xa, monkeypatch):
    # Item 2: one failing target must not stop the others.
    real_write = fsutil.atomic_write

    def flaky(path, data, mode=None):
        if Path(path).parent.name == ".codex":
            raise PermissionError(13, "Permission denied")
        real_write(path, data, mode)

    monkeypatch.setattr(fsutil, "atomic_write", flaky)
    code, out, _ = run_xa("sync")
    assert code == 1
    assert "codex    ~/.codex/AGENTS.md: failed: " in out
    assert "Permission denied" in out
    for name in ("claude", "agy", "copilot"):
        assert paths(home)[name].exists()


def test_sync_target_xa_error_is_reported_per_target(home, source, run_xa, monkeypatch):
    def refuse(self, path, data, mode=None):
        raise fsutil.XaError("simulated refusal")

    monkeypatch.setattr(fsutil.Scope, "write", refuse)
    code, out, _ = run_xa("sync", "--only", "codex,agy")
    assert code == 1
    assert out.count("failed: simulated refusal") == 2


def test_sync_refuses_target_that_changed_after_planning(home, source, run_xa, monkeypatch):
    # Item 2: re-read before writing; a different file means someone else changed it.
    codex = write(paths(home)["codex"], "# mine\n")
    real_plan = sync.plan_sync

    def plan_then_edit(*args, **kwargs):
        plan = real_plan(*args, **kwargs)
        codex.write_text("# edited meanwhile\n", encoding="utf-8")
        return plan

    monkeypatch.setattr(sync, "plan_sync", plan_then_edit)
    code, out, _ = run_xa("sync", "--only", "codex")
    assert code == 1
    assert "refused: the file changed after xa read it" in out
    assert codex.read_text(encoding="utf-8") == "# edited meanwhile\n"
    assert not backups(home).exists()


@pytest.mark.parametrize("mode", [(), ("--dry-run",), ("--check",)])
def test_sync_refuses_target_whose_parent_is_a_file(home, source, run_xa, mode):
    # Item 2: planning finds problems, so dry-run, --check and doctor see them too.
    write(home / ".copilot", "a file, not a folder")
    code, out, _ = run_xa("sync", *mode)
    assert code == 1
    assert "copilot  ~/.copilot/copilot-instructions.md: refused: ~/.copilot is not a folder" in out
    assert (home / ".copilot").read_text(encoding="utf-8") == "a file, not a folder"


@pytest.mark.parametrize("mode", [(), ("--dry-run",), ("--check",)])
def test_sync_refuses_read_only_target(home, source, run_xa, mode):
    codex = write(paths(home)["codex"], "# mine\n")
    os.chmod(codex, stat.S_IREAD)
    try:
        code, out, _ = run_xa("sync", "--only", "codex", *mode)
    finally:
        os.chmod(codex, stat.S_IREAD | stat.S_IWRITE)
    assert code == 1
    assert "refused: is read-only" in out
    assert codex.read_text(encoding="utf-8") == "# mine\n"


def test_sync_refuses_hard_linked_target(home, source, tmp_path, run_xa):
    codex = write(paths(home)["codex"], "# mine\n")
    os.link(codex, tmp_path / "twin.md")
    code, out, _ = run_xa("sync", "--only", "codex")
    assert code == 1
    assert "2 hard links" in out
    assert (tmp_path / "twin.md").read_text(encoding="utf-8") == "# mine\n"


def test_sync_refuses_file_symlink_leaving_home(home, source, tmp_path, run_xa):
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    outside = write(tmp_path / "outside" / "AGENTS.md", "# elsewhere\n")
    link = paths(home)["codex"]
    link.parent.mkdir(parents=True)
    os.symlink(outside, link)
    code, out, _ = run_xa("sync", "--only", "codex", "--check")
    assert code == 1
    assert "refused: is a symlink to" in out
    assert outside.read_text(encoding="utf-8") == "# elsewhere\n"


def test_codex_and_copilot_home_move_their_targets(home, source, tmp_path, monkeypatch, run_xa):
    # Item 10: without --home and XA_HOME, follow CODEX_HOME and COPILOT_HOME.
    # Batch 5, M4: each must name an existing folder (tests for the other values: test_tool_dirs.py).
    monkeypatch.delenv("XA_HOME")
    codex_home = tmp_path / "codex-home"
    copilot_home = tmp_path / "copilot-home"
    codex_home.mkdir()
    copilot_home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.setenv("COPILOT_HOME", str(copilot_home))
    code, out, _ = run_xa("sync")
    assert code == 0
    assert (codex_home / "AGENTS.md").read_text(encoding="utf-8") == BLOCK + "\n"
    assert (copilot_home / "copilot-instructions.md").read_text(encoding="utf-8") == BLOCK + "\n"
    assert not (home / ".codex").exists()
    assert not (home / ".copilot").exists()
    assert (codex_home / "AGENTS.md").as_posix() in out


@pytest.mark.parametrize("how", ["xa-home", "home-option"])
def test_codex_home_is_ignored_when_home_is_given(home, source, tmp_path, monkeypatch, run_xa, how):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))
    if how == "home-option":
        monkeypatch.delenv("XA_HOME")
        code = run_xa("--home", home, "sync", "--only", "codex")[0]
    else:
        code = run_xa("sync", "--only", "codex")[0]
    assert code == 0
    assert paths(home)["codex"].exists()
    assert not (tmp_path / "codex-home").exists()


def test_codex_home_target_outside_home_is_backed_up(home, source, tmp_path, monkeypatch, run_xa):
    monkeypatch.delenv("XA_HOME")
    codex_home = tmp_path / "codex-home"
    write(codex_home / "AGENTS.md", "# mine\n")
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    assert run_xa("sync", "--only", "codex")[0] == 0
    saved = list(backups(home).glob("*/env-CODEX_HOME/AGENTS.md"))
    assert len(saved) == 1
    assert saved[0].read_text(encoding="utf-8") == "# mine\n"


@pytest.mark.parametrize(
    "content, warned",
    [
        ("# override\n", True),
        ("", False),
        (" \r\n\t", False),
        # Batch 5, M7: Codex trims whitespace but not U+FEFF, so a BOM alone is content to it.
        ("\ufeff", True),
        ("\ufeff \n", True),
    ],
)
def test_sync_warns_when_codex_override_hides_agents_md(home, source, run_xa, content, warned):
    write(home / ".codex" / "AGENTS.override.md", content)
    out = run_xa("sync")[1]
    assert ("AGENTS.override.md" in out) == warned
    assert "AGENTS.override.md" not in run_xa("sync", "--only", "claude")[1]


def test_recorded_sources_come_from_headers_and_markers(home, tmp_path, run_xa):
    # Item 11: doctor finds the --source that the targets were generated from.
    src = write(tmp_path / "notes" / "shared.md", "hello\n")
    assert run_xa("sync", "--source", src)[0] == 0
    recorded = sync.recorded_sources(UserDirs.for_home(home))
    assert recorded == {name: src.as_posix() for name in ("claude", "codex", "agy", "copilot")}


def test_source_from_display_understands_tilde(home, tmp_path):
    assert sync.source_from_display("~/.agents/instructions/x.md", home) == home / ".agents" / "instructions" / "x.md"
    assert sync.source_from_display(tmp_path.as_posix(), home) == tmp_path



# --- review round 3 ----------------------------------------------------------------------------


def _pretend_symlink(monkeypatch, *targets: Path) -> None:
    """This machine cannot create file symlinks: report the targets as links.

    The link "points" to the file itself, so writing through it lands in the
    same file, and deleting the link would delete that file.
    """
    real = os.path.islink
    wanted = {os.path.normcase(str(t)) for t in targets}
    monkeypatch.setattr(os.path, "islink", lambda p: os.path.normcase(str(p)) in wanted or real(p))


@pytest.mark.parametrize("name", ["claude", "codex"])
def test_remove_keeps_a_symlinked_target(home, source, run_xa, monkeypatch, name):
    # Item 3: never delete the user's link; write what is left (maybe nothing) through it.
    assert run_xa("sync", "--only", name)[0] == 0
    target = paths(home)[name]
    _pretend_symlink(monkeypatch, target)
    code, out, _ = run_xa("sync", "--remove", "--only", name)
    assert code == 0
    assert target.is_file()
    assert b"xa:" not in target.read_bytes()
    assert target.read_bytes().strip() == b""
    assert "deleted" not in out


def test_remove_still_deletes_a_plain_generated_file(home, source, run_xa):
    run_xa("sync", "--only", "claude")
    assert run_xa("sync", "--remove", "--only", "claude")[0] == 0
    assert not os.path.lexists(paths(home)["claude"])


def test_scope_delete_refuses_a_symlink(home, monkeypatch):
    target = write(home / ".codex" / "AGENTS.md", "mine\n")
    _pretend_symlink(monkeypatch, target)
    scope = fsutil.Scope.for_home(home, fsutil.Backup(home))
    with pytest.raises(fsutil.XaError) as info:
        scope.delete(target)
    assert "link" in str(info.value)
    assert target.read_text(encoding="utf-8") == "mine\n"



@pytest.mark.parametrize("arg", ["~/notes/shared.md", "~\\notes\\shared.md"])
def test_source_tilde_means_the_xa_home(home, run_xa, arg):
    # Item 10: PowerShell and cmd pass ~ through; xa reads it as its own home.
    if "\\" in arg and os.name != "nt":
        pytest.skip("backslash separates folders only on Windows")
    write(home / "notes" / "shared.md", "shared\n")
    code, out, _ = run_xa("sync", "--source", arg)
    assert code == 0
    assert "source: ~/notes/shared.md" in out
    assert "source=~/notes/shared.md" in (home / ".claude" / "rules" / "xa-shared.md").read_text(encoding="utf-8")


def test_source_tilde_follows_the_home_option(home, tmp_path, run_xa):
    other = tmp_path / "other-home"
    write(other / "notes" / "shared.md", "shared\n")
    code, out, _ = run_xa("--home", other, "sync", "--source", "~/notes/shared.md", "--dry-run")
    assert code == 0
    assert "source: ~/notes/shared.md" in out


def test_expand_home_leaves_other_paths_alone(tmp_path):
    from xa.fsutil import expand_home

    assert expand_home("~", tmp_path) == tmp_path
    assert expand_home("~/a/b.md", tmp_path) == tmp_path / "a" / "b.md"
    assert expand_home("notes/~/a.md", tmp_path) == Path("notes/~/a.md")
    assert expand_home("~other/a.md", tmp_path) == Path("~other/a.md")



def test_inline_reference_next_to_the_source_is_not_an_import(home, run_xa):
    # Item 12: Claude Code never looks next to the source; xa must not refuse for that file.
    folder = home / ".agents" / "instructions"
    write(folder / "notes.md", "details\n")
    write(folder / "shared.md", "Read @notes.md before you start.\n")
    assert run_xa("sync")[0] == 0


def test_inline_reference_with_tilde_starts_at_home(home, tmp_path, run_xa):
    write(home / "docs" / "guide.md", "guide\n")
    src = write(tmp_path / "elsewhere" / "shared.md", "Read @~/docs/guide.md first.\n")
    code, _, err = run_xa("sync", "--source", src)
    assert code == 2
    assert "@~/docs/guide.md (~/docs/guide.md exists" in err


def test_import_path_rules(tmp_path):
    from xa.markdown import import_path

    base, home = tmp_path / "base", tmp_path / "home"
    assert import_path("notes.md", base, home) == base / "notes.md"
    assert import_path("../x.md", base, home) == base / ".." / "x.md"
    assert import_path("~/docs/a.md", base, home) == home / "docs" / "a.md"
    absolute = tmp_path / "abs.md"
    assert import_path(str(absolute), base, home) == absolute


@pytest.mark.parametrize("mention", ["@docs", "@docs/", "@~/guides"])
def test_inline_reference_to_a_folder_is_not_an_import(home, run_xa, mention):
    # Round 4 addendum, item 4: Claude Code imports files only; a folder with that name is no import.
    write(home / ".claude" / "rules" / "docs" / "a.md", "a\n")
    write(home / "guides" / "b.md", "b\n")
    write(home / ".agents" / "instructions" / "shared.md", f"See {mention} for details.\n")
    code, _, err = run_xa("sync")
    assert code == 0, err


# --- review round 4 addendum, item 2 ----------------------------------------------------------------


@pytest.mark.parametrize("name", ["claude", "codex"])
def test_sync_and_remove_work_again_after_emptying_a_symlinked_target(home, source, run_xa, monkeypatch, name):
    assert run_xa("sync", "--only", name)[0] == 0
    target = paths(home)[name]
    _pretend_symlink(monkeypatch, target)
    code, out, _ = run_xa("sync", "--remove", "--only", name)
    assert code == 0 and "emptied (kept the symlink)" in out
    assert target.read_bytes() == b""
    code, out, _ = run_xa("sync", "--only", name)
    assert code == 0, out
    assert b"xa:" in target.read_bytes()
    assert run_xa("sync", "--remove", "--only", name)[0] == 0
    code, out, _ = run_xa("sync", "--remove", "--only", name)
    assert code == 0 and "unchanged" in out


@pytest.mark.parametrize("content", [b"", b"  \n\n", codecs.BOM_UTF8, codecs.BOM_UTF8 + b" \r\n"])
def test_an_empty_claude_target_counts_as_generated_by_xa(home, source, run_xa, content):
    target = write(paths(home)["claude"], content)
    code, out, _ = run_xa("sync", "--only", "claude")
    assert code == 0, out
    assert target.read_bytes().removeprefix(codecs.BOM_UTF8).startswith(b"<!-- xa:generated")
    assert target.read_bytes().startswith(codecs.BOM_UTF8) == content.startswith(codecs.BOM_UTF8)


@pytest.mark.parametrize("content", [b"", b"  \n\n", codecs.BOM_UTF8 + b" \r\n"])
def test_remove_leaves_an_empty_claude_target_alone(home, run_xa, content):
    target = write(paths(home)["claude"], content)
    code, out, _ = run_xa("sync", "--remove", "--only", "claude")
    assert code == 0 and "unchanged" in out
    assert target.read_bytes() == content



@pytest.mark.parametrize("target", NETWORK_PATHS)
def test_sync_refuses_a_network_path_without_opening_it(home, run_xa, monkeypatch, target):
    # Round 4 addendum 2, S2: checking it would send the user's Windows credentials to that server.
    write(home / ".agents" / "instructions" / "shared.md", f"Read @{target} first.\n")
    seen = guard_network(monkeypatch)
    code, _, err = run_xa("sync")
    assert seen == []
    assert code == 2 and "network location" in err


def test_sync_with_home_on_a_share_accepts_relative_mentions(home, run_xa, monkeypatch):
    # Batch 4, item D: --home on \\wsl.localhost\... does not make @docs/style.md a network location.
    write(home / ".agents" / "instructions" / "shared.md", "Style: see @docs/style.md and @~/notes.md.\n")
    treat_as_share(monkeypatch, home)
    code, _, err = run_xa("sync")
    assert code == 0, err


def test_sync_still_reports_a_relative_mention_that_exists_with_home_on_a_share(home, run_xa, monkeypatch):
    write(home / ".agents" / "instructions" / "shared.md", "Style: see @style.md.\n")
    write(home / ".claude" / "rules" / "style.md", "s\n")
    treat_as_share(monkeypatch, home)
    code, _, err = run_xa("sync")
    assert code == 2 and "@style.md (~/.claude/rules/style.md exists" in err and "network" not in err
