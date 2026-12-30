"""Filesystem helpers: directory links, safe removal, atomic writes, backups.

Safety rules enforced here:
- Junctions are removed with os.rmdir, symlinks with os.unlink. shutil.rmtree is
  never used; remove_tree() refuses links and removes nested links as links.
- Writes go through Scope, which checks the destination stays inside its root,
  backs up the existing file, then replaces it atomically.
- Folders that xa replaces are renamed into the backup (one atomic step), never
  copied and then deleted.
"""

from __future__ import annotations

import codecs
import contextlib
import errno
import filecmp
import hashlib
import os
import re
import secrets
import shutil
import stat
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Any, TypeAlias, TypeVar

TMP_SUFFIX = ".xa-tmp"
LINK_MARKER_SUFFIX = ".xa-link.txt"
# Windows virus scanners and indexers briefly lock new files; retry os.replace.
RETRY_DELAYS = (0.02, 0.05, 0.1, 0.2, 0.4)
LEFTOVER_MARK = ".xa-old-"  # set_aside names: .<name>.xa-old-<8 hex digits>
_LEFTOVER_NAME = re.compile(r"\.(.+)\.xa-old-[0-9a-f]{8}")  # set_aside adds secrets.token_hex(4); use fullmatch
# What create_dir_link makes on this platform, and the command that removes it (rmdir
# cannot remove a symlink on Linux and macOS).
LINK_WORD = "junction" if sys.platform == "win32" else "symlink"
REMOVE_LINK_COMMAND = "rmdir" if sys.platform == "win32" else "unlink"
# POSIX permission handling (private backup folders, copied file modes).
POSIX = os.name != "nt"
PRIVATE_DIR_MODE = 0o700

T = TypeVar("T")
StrPath: TypeAlias = "str | os.PathLike[str]"


class XaError(Exception):
    """A user-facing error. exit_code is what the CLI returns.

    Exit code 2 means nothing was changed; errors after the first change use 1.
    details are extra lines (each one printed on its own line).
    """

    def __init__(self, message: str, exit_code: int = 2, details: Iterable[str] | None = None) -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.details = list(details or [])

    def oneline(self) -> str:
        return "; ".join([str(self), *self.details])


class UnsafePathError(XaError):
    """A path would leave the directory xa is allowed to change."""


# --- links ---------------------------------------------------------------------


def _isjunction_by_reparse_tag(path: StrPath) -> bool:
    """Python 3.11 fallback: a junction is a mount-point reparse point. Junctions exist only on Windows."""
    if sys.platform != "win32":
        return False
    tag = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)
    if tag is None:
        return False
    try:
        st = os.lstat(path)
    except (OSError, ValueError):
        return False
    return bool(getattr(st, "st_reparse_tag", None) == tag)


if sys.version_info >= (3, 12):

    def is_junction(path: StrPath) -> bool:
        return os.path.isjunction(path)

else:  # pragma: no cover - only runs on Python 3.11
    is_junction = _isjunction_by_reparse_tag


def is_link(path: StrPath) -> bool:
    """True for symlinks and junctions, including broken ones."""
    return os.path.islink(path) or is_junction(path)


def link_kind(path: StrPath) -> str | None:
    if os.path.islink(path):
        return "symlink"
    if is_junction(path):
        return "junction"
    return None


def _strip_extended_prefix(raw: str) -> str:
    if raw.startswith("\\\\?\\UNC\\"):
        return "\\\\" + raw[8:]
    if raw.startswith(("\\\\?\\", "\\??\\")):
        return raw[4:]
    return raw


strip_extended_prefix = _strip_extended_prefix  # for other modules (mcp: the Codex trust key)


def read_link_target(link: Path) -> Path:
    """Where a symlink or junction points, as an absolute normalized path.

    Relative content starts at the real folder the link is in, as the system
    reads it. That folder differs from link.parent when a folder on the way is
    a link (~/.claude kept in a dotfiles folder). The result is then spelled
    from the nearest folder above the link that holds it, so it reads like the
    paths the user knows.
    """
    content = Path(_strip_extended_prefix(os.readlink(link)))
    if content.is_absolute():
        return Path(os.path.normpath(content))
    parent = Path(os.path.abspath(Path(link).parent))
    real = os.path.normpath(os.path.join(os.path.realpath(parent), content))
    for folder in (parent, *parent.parents):
        real_folder = os.path.realpath(folder)
        if is_within(real, real_folder):
            return Path(os.path.normpath(os.path.join(folder, os.path.relpath(real, real_folder))))
    return Path(real)  # on another drive (Windows)


def link_text(link: Path, target: Path, root: Path | None) -> str:
    """What create_dir_link writes into a symlink at link (Linux and macOS).

    When the folder the link is in and the target are both under root (the
    project, or home for the user layer), a path relative to the real folder
    the link is in, so the link still works after the root is moved. Both sides
    are real paths: the system starts a relative link at the real folder it is
    in. Otherwise the absolute real path. Without a root, the absolute path as given.
    """
    if root is None:
        return os.path.abspath(target)
    real_target = os.path.realpath(target)
    real_parent, real_root = os.path.realpath(link.parent), os.path.realpath(root)
    if is_within(real_parent, real_root) and is_within(real_target, real_root):
        return os.path.relpath(real_target, real_parent)
    return real_target


def _norm(path: StrPath) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def is_network_path(path: StrPath) -> bool:
    """True for a path that Windows opens over the network (SMB or WebDAV), judged from the string alone.

    Any file system call on such a path can send the user's Windows sign-in
    (an NTLM hash) to that machine, so xa never makes one for a path it read
    from a file. Covers \\\\host\\share, //host/share, \\\\?\\UNC\\..., \\\\.\\...,
    \\\\host@SSL\\... and the NT forms \\??\\UNC\\... and \\??\\GLOBALROOT\\Device\\Mup\\...,
    with either slash. Any other \\??\\ path counts too, except \\??\\C:\\....
    """
    text = os.fspath(path)
    if text[:2] in ("\\\\", "//", "\\/", "/\\") or PureWindowsPath(text).drive[:2] in ("\\\\", "//"):
        return True
    nt = text.replace("/", "\\")
    rest = nt[4:]
    return nt[:4] == "\\??\\" and not (rest[1:2] == ":" and rest[:1].isascii() and rest[:1].isalpha())


# Characters a shell may act on inside a double-quoted argument (sh, bash, PowerShell, cmd).
# PowerShell also takes the typographic quotes U+2018 to U+201F for quotes.
_SHELL_UNSAFE = frozenset("\"'$`\\!%^&|;<>()*?[]{}" + "".join(chr(code) for code in range(0x2018, 0x2020)))


def shell_safe(text: str) -> bool:
    """True when text can go between double quotes in a command the user copies and runs."""
    return not any(ch in _SHELL_UNSAFE or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text)


UNSAFE_NAME_NOTE = "The name has characters a shell would act on, so it is shown on its own line; quote it."


def command_with(command: str, value: str, what: str = "name") -> tuple[str, str]:
    """(command ending with value, "") when value is shell_safe.

    Otherwise (command ending with a placeholder, value): the caller prints value
    on its own line, so no command the user copies runs what a name smuggles in.
    """
    if shell_safe(value):
        return f"{command} {value}", ""
    return f"{command} <the {what} below>", value


def same_path(a: StrPath, b: StrPath) -> bool:
    return _norm(a) == _norm(b)


def same_folder(a: StrPath, b: StrPath) -> bool:
    """True when a and b are one folder: the same spelling, the same real path, or, for two
    existing local paths, the same folder to the system (os.path.samefile).

    The last check catches what the strings miss: macOS ignores case by default
    (/users/me is /Users/me), and Windows has short names. A network path is
    compared as a string only: see is_network_path. A failing samefile counts as different.
    """
    if same_path(a, b):
        return True
    if is_network_path(a) or is_network_path(b):
        return False
    if same_path(os.path.realpath(a), os.path.realpath(b)):
        return True
    try:
        return os.path.samefile(a, b)
    except (OSError, ValueError):
        return False


def points_to(link: Path, expected: Path) -> bool:
    """True when the link resolves to the expected directory."""
    try:
        if same_path(read_link_target(link), expected):
            return True
    except OSError:
        return False
    try:
        return os.path.samefile(link, expected)
    except OSError:
        return False


def entry_state(path: Path, expected_target: Path) -> str:
    """Classify path: missing, ok, wrong, broken (links), dir or file."""
    if not os.path.lexists(path):
        return "missing"
    if is_link(path):
        if not os.path.exists(path):
            return "broken"
        return "ok" if points_to(path, expected_target) else "wrong"
    if os.path.isdir(path):
        return "dir"
    return "file"


def create_dir_link(link: Path, target: Path, root: Path | None = None) -> None:
    """Create a directory junction (Windows) or symlink (elsewhere) at link.

    A junction always holds an absolute path. A symlink holds what link_text
    says: relative when link and target are under root, absolute otherwise.
    """
    if sys.platform == "win32":
        import _winapi

        # CreateJunction(target, junction): the first argument is what it points to.
        _winapi.CreateJunction(os.path.abspath(target), str(link))
    else:
        os.symlink(link_text(link, target, root), link, target_is_directory=True)


def remove_link(path: Path) -> None:
    """Remove a symlink or junction. The target is never touched.

    A read-only junction (Windows) has its own flag cleared first; see _make_writable.
    """
    if os.path.islink(path):
        remover: Callable[[Path], None] = os.unlink
    elif is_junction(path):
        remover = os.rmdir
    else:
        raise XaError(f"refusing to remove {path}: it is not a link")
    try:
        remover(path)
    except PermissionError:
        _make_writable(path)
        _with_retry(remover, path)


def _with_retry(func: Callable[..., T], *args: Any) -> T:
    """Call func, retrying while Windows reports a transient sharing lock."""
    for delay in RETRY_DELAYS:
        try:
            return func(*args)
        except PermissionError:
            time.sleep(delay)
    return func(*args)


def _make_writable(path: Path, extra: int = 0) -> None:
    """Clear the read-only flag of path itself, never of what a link points to.

    POSIX: links are skipped; chmod would follow a symlink to its target, and a
    symlink has no mode of its own. Windows: a junction or symlink keeps its own
    read-only attribute; where Python supports it (3.13+), say explicitly not to
    follow the link, since chmod follows symlinks there by default.
    """
    link = is_link(path)
    if link and POSIX:
        return
    mode = stat.S_IREAD | stat.S_IWRITE | extra
    with contextlib.suppress(OSError, NotImplementedError):
        if link and os.chmod in os.supports_follow_symlinks:
            os.chmod(path, mode, follow_symlinks=False)
        else:
            os.chmod(path, mode)


def _unlink_file(path: Path) -> None:
    """Delete a file; clear a read-only flag and retry transient locks."""
    try:
        os.unlink(path)
    except PermissionError:
        _make_writable(path)
        _with_retry(os.unlink, path)


def _remove_empty_dir(path: Path) -> None:
    try:
        os.rmdir(path)
    except PermissionError:
        _make_writable(path, stat.S_IEXEC)
        _with_retry(os.rmdir, path)


def remove_tree(path: Path) -> None:
    """Delete a real directory tree. Nested links are removed, never followed.

    Without recursion (a crafted tree can be deeper than Python's recursion
    limit): files and links go first, folder by folder, then the folders,
    each after everything inside it.
    """
    if is_link(path):
        raise XaError(f"refusing to delete {path} as a tree: it is a link")
    folders = [path]  # each folder comes after the folder it is in
    for folder in folders:  # grows while it runs
        with os.scandir(folder) as it:
            entries = list(it)
        for entry in entries:
            child = Path(entry.path)
            if is_link(child):
                remove_link(child)
            elif entry.is_dir(follow_symlinks=False):
                folders.append(child)
            else:
                _unlink_file(child)
    for folder in reversed(folders):
        _remove_empty_dir(folder)


def is_cross_volume(exc: OSError) -> bool:
    """True when a rename failed because source and destination are on different volumes."""
    return exc.errno == errno.EXDEV


def rename_path(src: Path, dst: Path) -> None:
    """os.rename (atomic on one volume), retrying transient Windows locks."""
    _with_retry(os.rename, src, dst)


def same_volume(a: Path, b: Path) -> bool:
    """True when two existing paths (links followed) are on the same volume."""
    return os.stat(a).st_dev == os.stat(b).st_dev


def move_dir(src: Path, dst: Path, exit_code: int = 2) -> None:
    """Rename a directory. Refuses to merge into an existing destination."""
    if os.path.lexists(dst):
        raise XaError(f"cannot move {src} to {dst}: destination exists", exit_code)
    try:
        rename_path(src, dst)
    except OSError as exc:
        if is_cross_volume(exc):
            raise XaError(
                f"cannot move {src} to {dst}: they are on different volumes; move it by hand", exit_code
            ) from exc
        raise


def set_aside(path: Path) -> Path:
    """Rename path to .<name>.xa-old-<random> in the same folder (same volume)."""
    while True:
        candidate = path.parent / f".{path.name}{LEFTOVER_MARK}{secrets.token_hex(4)}"
        if not os.path.lexists(candidate):
            rename_path(path, candidate)
            return candidate


def remove_set_aside(path: Path) -> None:
    """Delete a folder set_aside made: every SKILL.md first, then the rest.

    A copy that is only half deleted then has no SKILL.md, so no tool takes
    it for a skill.
    """
    if is_link(path):
        raise XaError(f"refusing to delete {path} as a tree: it is a link")
    skill_files = [
        child for _rel, kind, child in _iter_tree(path) if kind == "file" and child.name.casefold() == "skill.md"
    ]
    for skill_md in skill_files:
        _unlink_file(skill_md)
    remove_tree(path)


def leftover_original(name: str) -> str | None:
    """The folder name set_aside renamed into `name`; None when xa cannot have made `name`.

    The original must be a valid skill name made of shell-safe characters, so
    a folder planted with a crafted name is never taken for a leftover.
    """
    match = _LEFTOVER_NAME.fullmatch(name)
    if match is None or not shell_safe(match.group(1)):
        return None
    try:
        return validate_name(match.group(1))
    except XaError:
        return None


def find_leftovers(folder: Path, original: str | None = None) -> list[Path]:
    """Folders set_aside made in folder (from `original`, or any name) that a cleanup did not finish deleting."""
    try:
        with os.scandir(folder) as it:
            found = [
                Path(e.path)
                for e in it
                if (name := leftover_original(e.name)) is not None
                and original in (None, name)
                and e.is_dir(follow_symlinks=False)
            ]
    except OSError:
        return []
    return sorted(found)


def leftover_removable(leftover: Path, shared: Path, moved: Mapping[str, Path] | None = None) -> bool:
    """True when xa may delete leftover: it holds no link, and each of its files
    has a file with the same content at the same place under shared.

    A leftover is usually a half-deleted copy, so this compares file by file (a
    file missing from the leftover is fine), never a hash of the whole tree. It
    never enters a link (os.walk enters junctions on older Pythons).
    moved: for a dry run, the folders a planned move brings into shared, by
    name ({"demo": .claude/skills/demo}); their files count as if moved.
    """
    if is_link(leftover):
        return False
    try:
        for rel, kind, path in _iter_tree(leftover):
            first, _, rest = rel.partition("/")
            coming = (moved or {}).get(first) if rest else None
            twin = coming.joinpath(*rest.split("/")) if coming is not None else shared.joinpath(*rel.split("/"))
            if kind == "link" or not stat.S_ISREG(os.lstat(path).st_mode) or not twin.is_file():
                return False
            if os.path.samefile(path, twin) or not filecmp.cmp(path, twin, shallow=False):
                return False
    except OSError:
        return False
    return True


def delete_yourself(root_shown: str) -> str:
    """The fix for a folder the user must check and delete; its path relative to root follows on its own line."""
    return f"Check the folder, then delete it yourself. Its path, relative to {root_shown}:"


def leftover_note(
    path: Path,
    shown: str,
    shared: Path,
    shared_shown: str,
    rerun: str,
    root: Path,
    root_shown: str,
    moved: Mapping[str, Path] | None = None,
) -> tuple[str, str, str]:
    """(message, fix, path to show on its own line) for a leftover set-aside folder.

    rerun: the command that deletes it when leftover_removable allows. xa never
    prints a delete command: a folder name could carry shell syntax. Nor the
    absolute path: the project folder's own name could. The path shown is
    relative to root (root_shown says what that is). moved: see leftover_removable.
    """
    if leftover_removable(path, shared, moved):
        return (
            (
                f"{shown} is a copy xa set aside and did not finish deleting. Every file in it is also in "
                f"{shared_shown}."
            ),
            f"Run `{rerun}`: it deletes the folder.",
            "",
        )
    return (
        (
            f"{shown} is a copy xa set aside and did not finish deleting. Some files in it are not in "
            f"{shared_shown}, differ from it, or are links, so xa does not delete it."
        ),
        delete_yourself(root_shown),
        rel_display(path, root),
    )


def _entries(folder: Path, rel: str) -> Iterator[tuple[str, Path, bool]]:
    """(relative posix path, path, is a real folder) for each entry of folder, by name."""
    with os.scandir(folder) as it:
        entries = sorted(it, key=lambda e: e.name)
    return iter([(f"{rel}/{e.name}" if rel else e.name, Path(e.path), e.is_dir(follow_symlinks=False)) for e in entries])


def _iter_tree(root: Path) -> Iterable[tuple[str, str, Path]]:
    """Yield (relative posix path, kind, absolute path) without following nested links.

    Depth first, by name, and without recursion: a crafted tree can be deeper
    than Python's recursion limit.
    """
    stack = [_entries(root, "")]
    while stack:
        item = next(stack[-1], None)
        if item is None:
            stack.pop()
            continue
        rel, child, is_dir = item
        if is_link(child):
            yield rel, "link", child
        elif is_dir:
            stack.append(_entries(child, rel))
        else:
            yield rel, "file", child


def _entry_digest(kind: str, path: Path) -> bytes:
    if kind == "link":
        return ("link:" + os.readlink(path)).encode("utf-8", "surrogatepass")
    return hashlib.sha256(path.read_bytes()).digest()


def tree_hash(root: Path) -> str:
    """SHA-256 over sorted (relative path, content) pairs. Follows root if it is a link."""
    h = hashlib.sha256()
    for rel, kind, path in sorted(_iter_tree(Path(root))):
        h.update(kind.encode() + b"\0" + rel.encode("utf-8", "surrogatepass") + b"\0")
        h.update(_entry_digest(kind, path))
    return h.hexdigest()


def tree_differences(a: Path, b: Path, a_label: str = "first", b_label: str = "second") -> list[str]:
    """Human-readable list of files that differ between two trees."""
    left = {rel: _entry_digest(kind, p) for rel, kind, p in _iter_tree(Path(a))}
    right = {rel: _entry_digest(kind, p) for rel, kind, p in _iter_tree(Path(b))}
    out = []
    for rel in sorted(set(left) | set(right)):
        if rel not in right:
            out.append(f"only in {a_label}: {rel}")
        elif rel not in left:
            out.append(f"only in {b_label}: {rel}")
        elif left[rel] != right[rel]:
            out.append(f"differs: {rel}")
    return out


def copy_tree(src: Path, dst: Path) -> None:
    """Copy a tree for backup. Nested links become small marker files."""
    dst.mkdir(parents=True, exist_ok=True)
    for rel, kind, path in _iter_tree(Path(src)):
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if kind == "link":
            marker = out.with_name(out.name + LINK_MARKER_SUFFIX)
            marker.write_text(f"{link_kind(path)} -> {os.readlink(path)}\n", encoding="utf-8")
        else:
            shutil.copy2(path, out)


# --- paths -----------------------------------------------------------------------


def is_within(path: StrPath, root: StrPath, resolve: bool = False) -> bool:
    if resolve:
        p, r = os.path.realpath(path), os.path.realpath(root)
    else:
        p, r = os.path.abspath(path), os.path.abspath(root)
    p, r = os.path.normcase(os.path.normpath(p)), os.path.normcase(os.path.normpath(r))
    try:
        return os.path.commonpath([p, r]) == r
    except ValueError:  # different drives
        return False


def all_ancestors(path: Path) -> list[Path]:
    """path itself, then every parent up to the filesystem root."""
    return [path, *path.parents]


def _posix(path: StrPath) -> str:
    return Path(os.path.abspath(path)).as_posix()


def _first_link(path: StrPath, root: StrPath) -> Path | None:
    """The first component below root (on the way to path) that is a link."""
    current = Path(os.path.abspath(root))
    for part in Path(os.path.relpath(os.path.abspath(path), current)).parts:
        current = current / part
        if is_link(current):
            return current
    return None


def ensure_within(path: StrPath, root: StrPath, resolve: bool = False, verb: str = "write") -> Path:
    """Raise UnsafePathError unless path stays inside root.

    With resolve=True the real location (links followed) must stay inside too.
    """
    if not is_within(path, root):
        raise UnsafePathError(f"refusing to {verb} {_posix(path)}: it is outside {_posix(root)}")
    if resolve and not is_within(path, root, resolve=True):
        real = Path(os.path.realpath(path)).as_posix()
        message = f"refusing to {verb} {_posix(path)}: it resolves to {real}, outside {_posix(root)}"
        link = _first_link(path, root)
        if link is not None:
            try:
                target = read_link_target(link).as_posix()
            except OSError:
                target = "an unreadable target"
            message += f" ({_posix(link)} is a {link_kind(link)} to {target})"
        raise UnsafePathError(message)
    return Path(path)


def validate_name(name: str) -> str:
    """A skill name must be one plain folder name."""
    bad = (
        not name
        or name.startswith(".")
        or name != name.strip()
        or name.endswith(".")
        or any(ch in name for ch in ("/", "\\", ":", "\0"))
        or os.path.isabs(name)
    )
    if bad:
        raise XaError(f"invalid skill name {name!r}: use a single folder name such as my-skill")
    return name


def home_display(path: StrPath, home: StrPath) -> str:
    """Show paths under home as ~/..., others as absolute posix paths."""
    p = Path(os.path.abspath(path))
    h = Path(os.path.abspath(home))
    if is_within(p, h):
        rel = os.path.relpath(p, h)
        return "~" if rel == "." else "~/" + Path(rel).as_posix()
    return p.as_posix()


def expand_home(text: str, home: StrPath) -> Path:
    """Read a leading ~ as home: "~" alone, or "~/" ("~\\" too on Windows).

    Shells such as PowerShell and cmd pass ~ through unchanged; xa then uses
    its own home (--home or XA_HOME when given). Other text is a plain path.
    """
    if text == "~":
        return Path(home)
    separators = ("/", "\\") if os.name == "nt" else ("/",)
    if text.startswith("~") and text[1:2] in separators:
        return Path(home) / text[2:]
    return Path(text)


def rel_display(path: StrPath, root: StrPath) -> str:
    """Show a path relative to a project root, in posix form."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(root))
    return Path(rel).as_posix()


def link_target_display(link: Path, project: Path) -> str:
    """Where a link points, for messages: relative inside the project, absolute elsewhere."""
    target = read_link_target(link)
    return rel_display(target, project) if is_within(target, project) else target.as_posix()


# --- text ------------------------------------------------------------------------


def split_lines(text: str) -> list[str]:
    """Split on "\\n" only, keeping line endings (str.splitlines splits on more)."""
    if not text:
        return []
    parts = text.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def to_newline(text_lf: str, newline: str) -> str:
    return text_lf if newline == "\n" else text_lf.replace("\n", newline)


def detect_newline(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    return "\r\n" if crlf and crlf >= lf else "\n"


@dataclass
class TextDoc:
    """A UTF-8 text file: content without BOM, original newlines untouched."""

    text: str
    bom: bool = False
    newline: str = "\n"

    @classmethod
    def from_bytes(cls, data: bytes, name: str = "file") -> TextDoc:
        bom = data.startswith(codecs.BOM_UTF8)
        if bom:
            data = data[len(codecs.BOM_UTF8) :]
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise XaError(f"{name} is not valid UTF-8; xa will not change it") from exc
        return cls(text=text, bom=bom, newline=detect_newline(text))

    @classmethod
    def read(cls, path: Path, name: str | None = None) -> TextDoc:
        return cls.from_bytes(Path(path).read_bytes(), name or str(path))

    def encode(self, text: str) -> bytes:
        data = text.encode("utf-8")
        return codecs.BOM_UTF8 + data if self.bom else data


def decode_for_display(data: bytes | None) -> str:
    if data is None:
        return ""
    data = data.removeprefix(codecs.BOM_UTF8)
    return data.decode("utf-8", errors="replace")


# --- writing ---------------------------------------------------------------------


def replace_problem(path: Path) -> str | None:
    """Why an existing file must not be replaced (os.replace) in place, or None."""
    if not os.path.isfile(path):
        return "exists but is not a regular file"
    st = os.stat(path)
    if not st.st_mode & stat.S_IWUSR:
        return "is read-only; clear the read-only flag first if xa should change it"
    if st.st_nlink > 1:
        return f"has {st.st_nlink} hard links; replacing it would split them, so xa leaves it alone"
    return None


def parent_problem(path: Path) -> Path | None:
    """The nearest existing ancestor of path when it is not a folder, else None."""
    parent = Path(path).parent
    while not os.path.lexists(parent):
        if parent.parent == parent:
            return None
        parent = parent.parent
    return None if os.path.isdir(parent) else parent


def _existing_mode(path: Path) -> int | None:
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        return None


def _default_mode() -> int:
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def final_mode(current: int | None, bound: int | None, default: int | None = None) -> int:
    """Permissions for a file xa writes.

    current: the existing file's mode (None for a new file).
    bound: an upper limit (POSIX: the .mcp.json mode for MCP outputs). The
    result keeps only the bits that bound also allows: an existing file never
    gets wider access, and a new file gets no more than the umask allows.
    default: a new file's mode before the bound (default: from the umask).
    The owner can always write, so a failed attempt can be cleaned up.
    """
    base = (_default_mode() if default is None else default) if current is None else current
    if bound is not None:
        base &= bound
    return base | stat.S_IWUSR


def _discard(path: str) -> None:
    """Remove a temp file, clearing a read-only flag first."""
    _make_writable(Path(path))
    with contextlib.suppress(OSError):
        _with_retry(os.unlink, path)


def atomic_write(path: Path, data: bytes, mode: int | None = None) -> None:
    """Write via a temp file in the same directory, then os.replace.

    mode: an upper limit for the permissions (see final_mode); None keeps the
    old file's mode. The result is never read-only, so a failed attempt can
    always be cleaned up.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new_mode = final_mode(_existing_mode(path), mode)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=TMP_SUFFIX)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, new_mode)
        _with_retry(os.replace, tmp, path)
    except BaseException:
        _discard(tmp)
        raise


def _private_dir(path: Path) -> None:
    """Backups may contain secrets: keep xa's folders owner-only on POSIX."""
    if POSIX:
        os.chmod(path, PRIVATE_DIR_MODE)


class Backup:
    """Keeps what xa changes under <home>/.agents/xa/backups/<stamp>/."""

    def __init__(self, home: Path, now: datetime | None = None) -> None:
        self.home = Path(os.path.abspath(home))
        self.stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
        self._root: Path | None = None

    @property
    def base(self) -> Path:
        return self.home / ".agents" / "xa" / "backups"

    @property
    def root(self) -> Path:
        if self._root is None:
            ensure_within(self.base, self.home)
            self.base.mkdir(parents=True, exist_ok=True)
            _private_dir(self.base.parent)
            _private_dir(self.base)
            n = 1
            while True:
                candidate = self.base / (self.stamp if n == 1 else f"{self.stamp}-{n}")
                try:
                    candidate.mkdir()  # never reuse a folder from another run
                    break
                except FileExistsError:
                    n += 1
            _private_dir(candidate)
            self._root = candidate
        return self._root

    def path_for(self, rel: Path) -> Path:
        dest = self.root / rel
        ensure_within(dest, self.root)
        return dest

    def move_in(self, path: Path, rel: Path) -> Path:
        """Rename path into the backup.

        Raises OSError (see is_cross_volume) when the rename fails; the folders
        made for it are removed again, so a failure leaves nothing behind.
        """
        dest = self.path_for(rel)
        if os.path.lexists(dest):
            raise XaError(f"the backup {dest} already exists; nothing was moved")
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            rename_path(path, dest)
        except OSError:
            self._remove_empty_parents(dest.parent)
            raise
        return dest

    def _remove_empty_parents(self, folder: Path) -> None:
        """Remove empty folders from folder up to this run's backup folder (inclusive)."""
        root = self.root
        while is_within(folder, root):
            try:
                os.rmdir(folder)
            except OSError:
                return  # not empty (another backup is in it): keep it and its parents
            if same_path(folder, root):
                self._root = None
                return
            folder = folder.parent

    def copy_in(self, path: Path, rel: Path) -> Path:
        dest = self.path_for(rel)
        if os.path.lexists(dest):
            return dest  # keep the first (original) copy
        if os.path.isfile(path):
            # Regular files, and file symlinks (their content is what matters).
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
        elif os.path.isdir(path) and not is_link(path):
            copy_tree(path, dest)
        else:
            # Directory links and broken links: record where they pointed.
            dest.parent.mkdir(parents=True, exist_ok=True)
            marker = dest.with_name(dest.name + LINK_MARKER_SUFFIX)
            marker.write_text(f"{link_kind(path)} -> {os.readlink(path)}\n", encoding="utf-8")
            dest = marker
        return dest

    def save_home(self, path: Path) -> Path:
        path = Path(os.path.abspath(path))
        if not is_within(path, self.home):
            raise UnsafePathError(f"refusing to back up {path}: it is outside {self.home}")
        return self.copy_in(path, Path(os.path.relpath(path, self.home)))

    def save_project(self, project: Path, path: Path) -> Path:
        project = Path(os.path.abspath(project))
        path = Path(os.path.abspath(path))
        ensure_within(path, project)
        name = project.name or "project"
        return self.copy_in(path, Path("projects") / name / os.path.relpath(path, project))


@dataclass
class Scope:
    """Where a command may write, and how it backs up what it replaces.

    roots: (allowed root, backup prefix) pairs. Home files keep their path
    relative to home in the backup; other roots go under their prefix.
    """

    backup: Backup
    roots: list[tuple[Path, str]] = field(default_factory=list)
    resolve: bool = False

    @classmethod
    def for_home(cls, home: Path, backup: Backup, extra: Iterable[tuple[Path, str]] = ()) -> Scope:
        # Home layout is chosen by the user (dotfile junctions are fine):
        # check the lexical path only.
        roots = [(Path(os.path.abspath(home)), "")]
        roots += [(Path(os.path.abspath(root)), prefix) for root, prefix in extra]
        return cls(backup=backup, roots=roots)

    @classmethod
    def for_project(cls, project: Path, backup: Backup) -> Scope:
        # Project content may come from an untrusted clone: also check where
        # links inside the project really lead.
        root = Path(os.path.abspath(project))
        return cls(backup=backup, roots=[(root, f"projects/{root.name or 'project'}")], resolve=True)

    def _root(self, path: Path) -> tuple[Path, str]:
        for root, prefix in self.roots:
            if is_within(path, root):
                ensure_within(path, root, resolve=self.resolve)
                return root, prefix
        ensure_within(path, self.roots[0][0], resolve=self.resolve)
        raise UnsafePathError(f"refusing to write {_posix(path)}")  # pragma: no cover - ensure_within raised

    def check(self, path: Path) -> Path:
        self._root(Path(os.path.abspath(path)))
        return Path(path)

    def _backup_rel(self, path: Path) -> Path:
        path = Path(os.path.abspath(path))
        root, prefix = self._root(path)
        rel = Path(os.path.relpath(path, root))
        return Path(prefix) / rel if prefix else rel

    def save(self, path: Path, as_path: Path | None = None) -> Path:
        """Copy path into the backup (as if it lived at as_path)."""
        return self.backup.copy_in(Path(path), self._backup_rel(as_path or path))

    def stash(self, path: Path) -> Path:
        """Rename a folder into the backup: one atomic step, nothing half-deleted.

        Raises OSError when the backup is on another volume (see is_cross_volume).
        """
        return self.backup.move_in(Path(path), self._backup_rel(path))

    def write(self, path: Path, data: bytes, mode: int | None = None) -> Path | None:
        """Back up the existing file (if any), then write atomically."""
        path = Path(os.path.abspath(path))
        self._root(path)
        dest = path
        if os.path.islink(path):
            # Keep the user's file symlink; write to the file it points to. Compare real paths on
            # both sides: home itself may be reached through a link (macOS /tmp and /var, Fedora
            # Silverblue /home), and the file may point into another allowed root
            # (<claude>/rules/xa-shared.md linked to ~/.claude/rules/xa-shared.md).
            dest = Path(os.path.realpath(path))
            if not any(is_within(dest, root, resolve=True) for root, _prefix in self.roots):
                allowed = " or ".join(_posix(root) for root, _prefix in self.roots)
                raise UnsafePathError(
                    f"refusing to write {_posix(path)}: it is a symlink to {dest.as_posix()}, outside {allowed}"
                )
        saved = self.save(path) if os.path.lexists(path) else None
        atomic_write(dest, data, mode)
        return saved

    def delete(self, path: Path) -> Path:
        """Back up, then delete a regular file. A symlink is the user's: never deleted."""
        path = self.check(Path(os.path.abspath(path)))
        if is_link(path):
            raise XaError(f"refusing to delete {_posix(path)}: it is a link (xa keeps links and writes through them)")
        saved = self.save(path)
        _unlink_file(path)
        return saved
