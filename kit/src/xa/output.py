"""Every line xa prints goes through say(), so control characters in names,
keys, paths or file content never reach the terminal raw.

One argument to say() is one line: newlines inside it are shown as \\x0a.
"""

from __future__ import annotations

import json
import re
import sys

# C0 and C1 control characters and DEL, except TAB (it cannot forge a line or a
# terminal code, and diffs and tables keep their layout).
_CONTROL = re.compile("[\x00-\x08\x0a-\x1f\x7f-\x9f]")


def clean(text: str) -> str:
    """Show control characters (except TAB) as \\xNN."""
    return _CONTROL.sub(lambda m: f"\\x{ord(m.group()):02x}", text)


def say(*lines: object, err: bool = False) -> None:
    """Print each argument as one line (stdout, or stderr with err=True).

    With no arguments nothing is printed; use say("") for an empty line.
    """
    stream = sys.stderr if err else sys.stdout
    for line in lines:
        print(clean(str(line)), file=stream)


def emit_json(data: object) -> None:
    """Print JSON. json.dumps escapes every control character itself."""
    print(json.dumps(data, indent=2))
