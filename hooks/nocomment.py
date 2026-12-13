#!/usr/bin/env python3
"""nocomment: stops the junk comments AI agents write into code.

Two ways to run it:
  * Claude Code PreToolUse hook: reads the Write/Edit call as JSON on stdin and
    blocks it, with a reason, if it adds junk comments. Claude then rewrites.
  * `python nocomment.py --staged`: a git pre-commit check for any AI tool
    (Cursor, Codex, Copilot...). Exits 1 if the staged changes add junk comments.

Only lines an edit ADDS are checked, never comments that were already there.
Standard library only. If this script crashes, the edit is allowed (fails open).
"""
import json
import os
import re
import subprocess
import sys

HASH = {"py", "rb", "sh", "bash", "zsh", "fish", "yml", "yaml", "toml", "r", "pl", "pm",
        "ex", "exs", "ps1", "psm1", "tf", "hcl", "php", "jl", "nim", "coffee",
        "dockerfile", "makefile"}
SLASH = {"js", "jsx", "ts", "tsx", "mjs", "cjs", "java", "kt", "kts", "go", "rs", "c", "h",
         "cc", "cpp", "cxx", "hpp", "cs", "swift", "scala", "dart", "php", "groovy",
         "gradle", "vue", "svelte", "css", "scss", "less", "sol", "zig", "tf", "hcl"}
DASH = {"sql", "lua", "hs", "elm"}
HTML = {"html", "htm", "xml", "vue", "svelte", "php"}

# Comments that are tooling or tracked work, not prose: never flagged.
SKIP = re.compile(r"^(!|-\*-|type:|noqa|pylint|mypy|pyright|ruff|fmt:|isort|eslint|prettier|"
                  r"@ts-|ts-|istanbul|c8 |nolint|#?region|#?endregion|pragma|todo|fixme|"
                  r"xxx|hack|spdx|copyright|license|@|<reference|\$|go:|\+build|nosec|rubocop|phpcs|"
                  r"phpstan|psalm|biome-|deno-|tslint|jshint|nosonar|nosemgrep|swiftlint|clang-format)",
                  re.I)

# "the user" alone is left out on purpose: in code it usually means the app's end user.
CHAT = re.compile(
    r"\b(as (you |the user )?(requested|asked|suggested|wanted|instructed)\b(?! (in|by)\b)"
    r"|per (your|the user'?s?) (request|ask|instructions?|feedback)"
    r"|as (we )?discussed|per our (discussion|conversation|chat)"
    r"|you (asked|requested|wanted|mentioned)|let me\b"
    r"|i('ve| have)? (just )?(added|changed|updated|fixed|removed|replaced|refactored|"
    r"implemented|created|modified|moved|renamed)\b)", re.I)

_STAYS = r"(unchanged|remains?|stays?|omitted|here|goes here|as before|the same)"
PLACEHOLDER = re.compile(
    r"^(\.\.\.|…)\s*((existing|rest|other|remaining|previous|unchanged|same|more|code)\b|$)"
    r"|\b(rest|remainder) of (the )?(code|file|implementation|function|class|method|"
    r"component|module|logic)\b(\s*(\.\.\.|…)?\s*$|( \w+){0,2} " + _STAYS + r")"
    r"|^(keep (the )?)?existing (code|implementation|logic|methods|functions|imports|tests)\b"
    r"(\s*(\.\.\.|…)?\s*$| " + _STAYS + r")"
    r"|\b(other|remaining|previous) (code|methods|functions|logic|imports|tests) " + _STAYS +
    r"|\b(code|implementation) (omitted|unchanged)\b|\bsame as before\b", re.I)

NARRATE = re.compile(
    r"\b(no longer (needed|used|necessary|required)"
    r"|previously (this|it|we|was|used|returned|called|did)\b"
    r"|instead of the (old|previous|original)\b"
    r"|(old|original|previous) (code|implementation|version|logic|approach|behaviou?r)\b"
    r"|(this|the) (fix|change) (for|to|is|makes|ensures|prevents)\b"
    r"|fix(es|ed)? (the )?(bug|issue) (where|with|that)\b"
    r"|now (uses|returns|handles|supports|calls|checks|correctly|properly|also)\b"
    r"|(changed|moved|renamed|switched) from \S+( \S+){0,3} to\b)", re.I)

# Only checked on the first line of a comment, so "...can be\n# changed by" passes.
# Words that are often adjectives ("Fixed pieces", "Updated rows are...") need a
# change-like word after them.
NARRATE_START = re.compile(
    r"^(added|changed|refactored|renamed|replaced|rewrote|rewritten|cleaned up)\b(?![-_])"
    r"|^(fixed|updated|modified|removed|deleted|moved|switched|improved|simplified)\s+"
    r"(the|a|an|to|for|this|that|it|its|some|all|support|logic|check|checks|handling|bugs?|"
    r"issues?|errors?|typos?|imports?|code|functions?|methods?|unused|old|dead|duplicate|"
    r"redundant|extra|deprecated|broken|missing|how|so|per|as|in|from|with|by)\b", re.I)

LOOKS_LIKE_CODE = re.compile(r"[(){}=;]|:\s*$")
BANNER = re.compile(r"^\s*(#{2,}|/{3,}|-{3,})|[=#*~-]{3,}")

RULES = [
    ("talks about the chat", CHAT),
    ("placeholder: real code may be lost", PLACEHOLDER),
    ("narrates the change", NARRATE),
]

STOP = {"the", "a", "an", "to", "of", "for", "and", "in", "on", "at", "with", "this", "that",
        "is", "are", "be", "it", "from", "into", "as", "we", "here", "then", "now", "our",
        "its", "by"}

POLICY = """nocomment is on. When you write code comments:
- Write a comment only when it explains WHY: a constraint, a gotcha, a non-obvious reason. Write it as a present-tense fact.
- Never narrate the change ("Added X", "Updated to use Y", "Fixed bug where..."). That belongs in the commit message.
- Never refer to this conversation ("as requested", "per the user").
- Never restate the code ("# import os" above "import os").
- Never replace real code with a placeholder ("... existing code ..."). Write it in full or use Edit.
A hook blocks edits that add these comments."""


def lang(path):
    """Comment syntax for a file: (line tokens, has /* */ blocks, has <!-- --> blocks)."""
    name = os.path.basename(path).lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else name
    toks = [t for t, group in (("#", HASH), ("//", SLASH), ("--", DASH)) if ext in group]
    if not toks and ext not in HTML:
        return None
    return toks, ext in SLASH, ext in HTML


def comment_of(line, toks, cblock, html):
    """(comment text, code before it on the same line or None), or None if no comment."""
    s = line.strip()
    if html and s.startswith("<!--"):
        return s[4:].replace("-->", "").strip(), None
    if cblock and s.startswith("/*"):
        return s[2:].replace("*/", "").strip("* ").strip(), None
    if cblock and s.startswith("*/"):
        return "", None
    if cblock and s.startswith("* ") and not any(c in s for c in "{};="):  # /** ... */ body
        return s[1:].strip(), None
    for t in toks:
        if s.startswith(t):
            return s[len(t):].strip(), None
    for t in toks:  # trailing comment after code, outside any string
        i = line.find(" " + t)
        while i != -1:
            before = line[:i]
            if all(before.count(q) % 2 == 0 for q in "\"'`"):
                return line[i + 1 + len(t):].strip(), before
            i = line.find(" " + t, i + 1)
    return None


def _norm(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def repeats_code(comment, code):
    """True when every meaningful word of a short comment is already in the code."""
    words = [_norm(w) for w in re.findall(r"[a-z0-9]+", comment.lower())]
    if not code or not 1 < len(words) <= 6 or LOOKS_LIKE_CODE.search(comment):
        return False
    meaningful = [w for w in words if w not in STOP]
    tokens = {_norm(t.lower()) for t in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", code)}
    return len(meaningful) >= 2 and all(w in tokens for w in meaningful)


def findings(path, new_text, old_text=""):
    """[(comment line, reason)] for junk comments that new_text adds over old_text."""
    kind = lang(path)
    if not kind:
        return []
    old = {l.strip() for l in old_text.splitlines()}
    lines = new_text.splitlines()
    parsed = [comment_of(l, *kind) for l in lines]

    def full_comment(j):  # a whole-line comment with words in it ("/**" alone does not count)
        return 0 <= j < len(lines) and bool(parsed[j]) and parsed[j][1] is None and bool(parsed[j][0])

    out = []
    for i, line in enumerate(lines):
        if not parsed[i] or line.strip() in old or "nocomment:keep" in line:
            continue
        text, code = parsed[i]
        if not text or SKIP.match(text):
            continue
        first = code is not None or not full_comment(i - 1)
        why = next((name for name, rx in RULES if rx.search(text)), None)
        if not why and first and NARRATE_START.search(text):
            why = "narrates the change"
        if not why:
            if BANNER.search(line):
                code = None  # section headers like "### Decoding table ###" are fine
            elif code is None and first and not full_comment(i + 1):
                # a one-line comment: compare it with the next line of code
                code = next((l for j, l in enumerate(lines[i + 1:], i + 1)
                             if l.strip() and not parsed[j]), None)
            if repeats_code(text, code):
                why = "repeats the code"
        if why:
            out.append((line.strip()[:120], why))
    return out


def read(path):
    try:
        if os.path.isfile(path) and os.path.getsize(path) < 2_000_000:
            with open(path, encoding="utf-8", errors="ignore") as f:
                return f.read()
    except OSError:
        pass
    return ""


def check(payload):
    tool = payload.get("tool_name")
    ti = payload.get("tool_input") or {}
    path = ti.get("file_path") or ""
    if path and not os.path.isabs(path):
        path = os.path.join(payload.get("cwd") or "", path)
    if tool == "Write":
        return findings(path, ti.get("content") or "", read(path))
    if tool == "Edit":
        return findings(path, ti.get("new_string") or "", ti.get("old_string") or "")
    if tool == "MultiEdit":
        return [h for e in ti.get("edits") or []
                for h in findings(path, e.get("new_string") or "", e.get("old_string") or "")]
    return []


def report(hits, where=""):
    shown = ["  %s%s   <- %s" % (where, text, why) for text, why in hits[:8]]
    if len(hits) > 8:
        shown.append("  ... and %d more" % (len(hits) - 8))
    return "\n".join(shown)


def deny(hits, path):
    reason = (
        "nocomment blocked this edit: it adds comments that do not help a reader.\n"
        + report(hits) + "\n\n"
        "Rewrite without them. Delete comments that narrate the change, talk about this "
        "conversation, or repeat the code. Keep a comment only if it explains WHY (a "
        "constraint, a gotcha), written as a present-tense fact. Never replace real code "
        "with a placeholder like '... existing code ...': write it in full, or use Edit to "
        "change only part of the file. If a flagged comment is truly needed, add "
        "'nocomment:keep' to that line."
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        },
        "systemMessage": "nocomment: blocked %d junk comment(s) in %s, Claude will rewrite it"
                         % (len(hits), os.path.basename(path) or "an edit"),
    }


def staged():
    """git pre-commit mode: check lines added in the staged diff. Returns exit code."""
    diff = subprocess.run(["git", "diff", "--cached", "-U0", "--no-color", "--no-ext-diff"],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="ignore").stdout
    path, hunk, msgs = None, [], []

    def flush():
        if path and hunk:
            hits = findings(path, "\n".join(hunk))
            if hits:
                msgs.append(report(hits, path + ": "))

    for line in diff.splitlines():
        if line.startswith("+++ "):
            flush()
            hunk, path = [], line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            flush()
            hunk = []
        elif line.startswith("+"):
            hunk.append(line[1:])
    flush()
    if msgs:
        print("nocomment: these staged lines add junk comments:\n" + "\n".join(msgs)
              + "\nRemove them, or add 'nocomment:keep' to a line that must stay.",
              file=sys.stderr)
        return 1
    return 0


def main():
    if "--policy" in sys.argv:
        print(POLICY)
        return 0
    if "--staged" in sys.argv:
        sys.stderr.reconfigure(errors="replace")  # Windows consoles can't print every character
        return staged()
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", "replace")
        if not raw.strip():
            return 0
        payload = json.loads(raw)
        hits = check(payload)
        if hits:
            print(json.dumps(deny(hits, (payload.get("tool_input") or {}).get("file_path", ""))))
    except Exception as exc:  # fail open: a bug here must never block all edits
        print("nocomment error (allowed the edit): %s" % exc, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
