"""Small builders shared by the unit tests."""

from __future__ import annotations

import os
from pathlib import Path

from xa import fsutil


def write(path: Path, text: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_bytes(text.encode("utf-8"))
    return path


def skill_text(name: str, description: str | None = None) -> str:
    desc = description if description is not None else f"Does {name}."
    return f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n"


def make_skill(root: Path, name: str, body: str | None = None, extra: dict | None = None) -> Path:
    """Create root/name/SKILL.md (valid frontmatter unless body is given)."""
    folder = root / name
    write(folder / "SKILL.md", body if body is not None else skill_text(name))
    for rel, content in (extra or {}).items():
        write(folder / rel, content)
    return folder


def make_link(link: Path, target: Path) -> Path:
    link.parent.mkdir(parents=True, exist_ok=True)
    fsutil.create_dir_link(link, target)
    return link


def make_broken_link(link: Path, gone_target: Path) -> Path:
    """Create a junction (or symlink) whose target no longer exists."""
    gone_target.mkdir(parents=True, exist_ok=True)
    make_link(link, gone_target)
    os.rmdir(gone_target)
    return link


def symlinks_supported(tmp_path: Path) -> bool:
    probe = tmp_path / "symlink-probe"
    try:
        os.symlink(tmp_path, probe, target_is_directory=True)
    except (OSError, NotImplementedError):
        return False
    os.unlink(probe)
    return True


def tree_snapshot(root: Path) -> dict[str, tuple]:
    """Every entry under root, without following nested links.

    Maps the relative path to ("dir",), ("file", bytes) or ("link", kind, target).
    """
    result: dict[str, tuple] = {}

    def walk(folder: Path, rel: str) -> None:
        with os.scandir(folder) as it:
            entries = sorted(it, key=lambda e: e.name)
        for entry in entries:
            child_rel = f"{rel}/{entry.name}" if rel else entry.name
            path = Path(entry.path)
            if fsutil.is_link(path):
                result[child_rel] = ("link", fsutil.link_kind(path), os.readlink(path))
            elif entry.is_dir(follow_symlinks=False):
                result[child_rel] = ("dir",)
                walk(path, child_rel)
            else:
                result[child_rel] = ("file", path.read_bytes())

    if os.path.isdir(root):
        walk(Path(root), "")
    return result


# Paths that make Windows connect to another machine (round 4 addendum 2, S2).
NETWORK_PATHS = (
    r"\\attacker\share\a.md",
    "//attacker/share/a.md",
    r"\\?\UNC\attacker\share\a.md",
    r"\\.\pipe\xa-probe",
    r"\\attacker@SSL\DavWWWRoot\a.md",
    # Batch 4, item D: NT forms, either slash.
    r"\??\UNC\attacker\share\a.md",
    "/??/UNC/attacker/share/a.md",
    r"\??\GLOBALROOT\Device\Mup\attacker\share\a.md",
    "/??/GLOBALROOT/Device/Mup/attacker/share/a.md",
)


def _network(value: object) -> bool:
    try:
        text = os.fspath(value)  # type: ignore[call-overload]
    except TypeError:
        return False
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    text = text.replace("/", "\\")
    if text[:2] == "\\\\":
        return True
    # \??\ starts an NT path: \??\UNC\... and \??\GLOBALROOT\Device\Mup\... reach other machines.
    rest = text[4:]
    return text[:4] == "\\??\\" and not (rest[1:2] == ":" and rest[:1].isalpha())


def treat_as_share(monkeypatch, *roots: Path) -> None:
    """Make xa take every path under roots for a network path, as for a project on \\\\wsl.localhost\\....

    No path is opened over the network: only xa's judgement changes.
    """
    from xa import doctor, fsutil, homes, markdown, sync

    real = fsutil.is_network_path

    def fake(path) -> bool:
        return real(path) or any(fsutil.is_within(path, root) for root in roots)

    for module in (fsutil, doctor, homes, markdown, sync):
        monkeypatch.setattr(module, "is_network_path", fake, raising=False)


def guard_network(monkeypatch) -> list[str]:
    """Record (and fail) every file system call that gets a network path; returns the record."""
    import builtins
    import io

    seen: list[str] = []

    def guarded(func):
        def check(*args, **kwargs):
            for arg in args[:2]:
                if _network(arg):
                    seen.append(f"{func.__name__}({arg!r})")
                    raise AssertionError(f"{func.__name__} got a network path: {arg!r}")
            return func(*args, **kwargs)

        return check

    targets = [
        (os, ("stat", "lstat", "open", "scandir", "listdir", "readlink")),
        (os.path, ("exists", "lexists", "isfile", "isdir", "islink", "realpath", "samefile")),
        (builtins, ("open",)),
        (io, ("open",)),
    ]
    for owner, names in targets:
        for name in names:
            monkeypatch.setattr(owner, name, guarded(getattr(owner, name)))
    return seen
