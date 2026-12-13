import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "hooks", "nocomment.py")
sys.path.insert(0, os.path.join(HERE, "..", "hooks"))

import nocomment as nc  # noqa: E402


def reasons(path, new, old=""):
    return [why for _, why in nc.findings(path, new, old)]


def write(path, content):
    return nc.check({"tool_name": "Write", "tool_input": {"file_path": path, "content": content}})


def edit(path, old, new):
    return nc.check({"tool_name": "Edit",
                     "tool_input": {"file_path": path, "old_string": old, "new_string": new}})


# --- junk that must be caught ---------------------------------------------------

@pytest.mark.parametrize("path,code", [
    ("a.py", "x = check(user)  # Added null check as requested\n"),
    ("a.ts", "// Per your request, we validate input here\nvalidate(input)\n"),
    ("a.js", "// As discussed, use the new client\nuse(client)\n"),
    ("a.go", "// As you asked, retries are capped at three\nretry()\n"),
    ("a.py", "# I've updated this to use the cache\nload()\n"),
    ("a.java", "// Let me handle the edge case\nhandle();\n"),
])
def test_chat_talk(path, code):
    assert reasons(path, code) == ["talks about the chat"]


@pytest.mark.parametrize("path,code", [
    ("a.py", "def f():\n    # ... existing code ...\n    return 1\n"),
    ("a.ts", "// ...rest of the file unchanged\n"),
    ("a.js", "// Rest of the implementation remains the same\n"),
    ("a.rb", "# other methods unchanged\n"),
    ("a.php", "// keep existing logic\n"),
])
def test_placeholder(path, code):
    assert reasons(path, code) == ["placeholder: real code may be lost"]


@pytest.mark.parametrize("path,code", [
    ("a.py", "# Updated to use the new API\ncall()\n"),
    ("a.ts", "// Fixed bug where total was negative\ntotal = abs(total)\n"),
    ("a.go", "// Refactored for clarity\nrun()\n"),
    ("a.py", "# Now uses UTC instead of local time\nts = now_utc()\n"),
    ("a.js", "// Changed from var to const\nconst a = 1\n"),
    ("a.sql", "-- Previously this was a LEFT JOIN\nSELECT 1;\n"),
    ("a.rs", "// This fix prevents the double charge\ncharge_once();\n"),
    ("a.py", "# Simplified the loop\nfor x in xs: pass\n"),
    ("a.py", "# Removed unused import\nimport sys\n"),
    ("a.ts", "// Moved to utils so both pages share it\nexport {}\n"),
])
def test_narration(path, code):
    assert reasons(path, code) == ["narrates the change"]


@pytest.mark.parametrize("path,code", [
    ("a.py", "# Import os\nimport os\n"),
    ("a.py", "# Return the result\nreturn result\n"),
    ("a.ts", "// Get user by id\nconst user = getUserById(id)\n"),
    ("a.js", "// Initialize the app\nconst app = initializeApp(config)\n"),
    ("a.py", "config = load_config()  # load config\n"),
    ("a.go", "// Set timeout\nsetTimeout(fn, 100)\n"),
])
def test_repeats_code(path, code):
    assert reasons(path, code) == ["repeats the code"]


def test_readme_example_catches_all_three():
    code = ("# Added null check as requested\n"
            "user = get_user(user_id)  # get user\n"
            "if user is None:\n"
            "    return None\n"
            "# ... rest of the code remains the same ...\n")
    assert reasons("a.py", code) == ["talks about the chat", "repeats the code",
                                     "placeholder: real code may be lost"]


def test_html_and_jsdoc_comments():
    assert reasons("a.html", "<!-- Added the footer as requested -->\n<footer></footer>\n")
    assert reasons("a.ts", "/**\n * Updated to use the new API\n */\nfunction f() {}\n")


# --- fine comments and code that must pass -----------------------------------------

@pytest.mark.parametrize("path,code", [
    ("a.py", "# The bank API drops ~1% of calls, so retry with backoff\nretry(call)\n"),
    ("a.ts", "// Safari < 17 has no structuredClone\nconst copy = clone(obj)\n"),
    ("a.py", "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n"),
    ("a.py", "x = f()  # type: ignore\ny = g()  # noqa: E501\n"),
    ("a.ts", "// eslint-disable-next-line no-console\nconsole.log(x)\n"),
    ("a.py", "# TODO: remove after the v2 migration\nold()\n"),
    ("a.ts", "/**\n * @param id the user id\n * @returns the user\n */\n"),
    ("a.py", 'url = "http://example.com/a#b"  \nprint("# not a comment")\n'),
    ("a.css", "* { margin: 0; }\nbody { margin: 0; }\n"),
    ("a.js", "const total = price\n  * rate;\n"),
    ("a.ts", "// Fixed-size buffer: the protocol caps frames at 4 KB\nconst buf = alloc(4096)\n"),
    ("a.py", "# Returns the previously selected item\nreturn sel\n"),
    ("a.py", "# Retry once\nretry()\n"),
    ("a.go", "// Copyright 2026 Example Inc.\npackage main\n"),
    ("a.py", "x = 1  # Added as requested nocomment:keep\n"),
    # false positives found by running it on Python's own standard library
    ("a.py", "# The value can be\n# changed by the user from the command line\nx = 1\n"),
    ("a.py", "# cert and key file means the user wants to authenticate.\nauth()\n"),
    ("a.py", "# The [:-1] is to take off the newline we added earlier\nline = line[:-1]\n"),
    ("a.py", "# Because these used to be builtins instead of keywords\nnames = []\n"),
    ("a.py", "# Honor any existing content-type header\nhdr = get()\n"),
    ("a.py", "if hasattr(x, 'code'):  # ...a function, or\n    pass\n"),
    ("a.py", "# This must\n# be changed to match.\nx = 1\n"),
    ("a.py", "# Long explanation of the\n# sys modules.\nimport sys\n"),
    ("a.py", "# if not keylist:\nif not keylist: pass\n"),
    ("a.py", "# calling CloseHandle as requested in [1]\nclose()\n"),
    ("a.py", "# Fixed pieces at the start?\nhead = parts[0]\n"),
    ("a.py", "# Modified keyword list is used in fetch_completions.\nkw = []\n"),
    ("a.py", "# We haven't moved from the start point.\nx = 1\n"),
    ("a.py", "# sys.stdin gets changed from within the shell\nx = 1\n"),
    ("a.py", "# if the case was changed or the new one is shorter\nx = 1\n"),
    ("a.py", "# The remainder of the file consists of leap seconds\nx = 1\n"),
    ("a.py", "# (as documented after reading the existing code)\nx = 1\n"),
    ("a.py", "##### Decimal class #####\nclass Decimal: pass\n"),
])
def test_allowed(path, code):
    assert reasons(path, code) == []


@pytest.mark.parametrize("path", ["notes.md", "data.json", "README", ".gitignore", "a.txt"])
def test_non_code_files_ignored(path):
    assert reasons(path, "# Added this as requested\n") == []


def test_existing_comments_are_not_flagged():
    old = "# Updated to use the new API\ncall()\n"
    assert edit("a.py", old, old + "other()\n") == []


def test_write_over_existing_file_only_checks_new_lines(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("# Updated to use the new API\ncall()\n", encoding="utf-8")
    assert write(str(f), "# Updated to use the new API\ncall()\nmore()\n") == []
    assert write(str(f), "# Updated to use the new API\ncall()\n# Added more as requested\nmore()\n")


def test_multiedit_checks_every_edit():
    payload = {"tool_name": "MultiEdit", "tool_input": {"file_path": "a.py", "edits": [
        {"old_string": "a()", "new_string": "a()  # fine"},
        {"old_string": "b()", "new_string": "# Added b as requested\nb()"},
    ]}}
    assert [w for _, w in nc.check(payload)] == ["talks about the chat"]


def test_other_tools_ignored():
    assert nc.check({"tool_name": "Bash", "tool_input": {"command": "echo '# Added x'"}}) == []


# --- the hook as Claude Code runs it ------------------------------------------------

def run(stdin, *args):
    return subprocess.run([sys.executable, SCRIPT, *args], input=stdin.encode("utf-8"),
                          capture_output=True)


def test_hook_denies_with_reason():
    p = {"tool_name": "Edit", "tool_input": {"file_path": "/x/app.py", "old_string": "a()",
                                             "new_string": "# Added retry as requested\na()"}}
    r = run(json.dumps(p))
    out = json.loads(r.stdout)
    hso = out["hookSpecificOutput"]
    assert r.returncode == 0
    assert hso["permissionDecision"] == "deny"
    assert "talks about the chat" in hso["permissionDecisionReason"]
    assert "app.py" in out["systemMessage"]


def test_hook_allows_clean_edit_silently():
    p = {"tool_name": "Write", "tool_input": {"file_path": "new_file_xyz.py", "content": "x = 1\n"}}
    r = run(json.dumps(p))
    assert r.returncode == 0 and r.stdout == b""


def test_hook_fails_open_on_bad_input():
    r = run("{not json")
    assert r.returncode == 0 and r.stdout == b"" and b"allowed the edit" in r.stderr


def test_empty_stdin_is_quiet():
    r = run("")
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""


def test_policy_text():
    r = run("", "--policy")
    assert r.returncode == 0 and b"Never narrate the change" in r.stdout


def test_non_ascii_input():
    p = {"tool_name": "Write", "tool_input": {"file_path": "a.py",
                                              "content": "# café → Added as requested\nx = 1\n"}}
    out = json.loads(run(json.dumps(p)).stdout)
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


# --- git pre-commit mode ------------------------------------------------------------

def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "app.py").write_text("# Updated earlier, already committed\nx = 1\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def staged(repo):
    return subprocess.run([sys.executable, os.path.abspath(SCRIPT), "--staged"], cwd=repo,
                          capture_output=True, text=True)


def test_staged_blocks_new_junk(repo):
    (repo / "app.py").write_text("# Updated earlier, already committed\nx = 1\n"
                                 "# Added y as requested\ny = 2\n", encoding="utf-8")
    git(repo, "add", ".")
    r = staged(repo)
    assert r.returncode == 1 and "app.py: # Added y as requested" in r.stderr


def test_staged_non_ascii_does_not_crash(repo):
    (repo / "app.py").write_text("# Updated earlier, already committed\nx = 1\n"
                                 "# Added café ł → as requested\ny = 2\n", encoding="utf-8")
    git(repo, "add", ".")
    r = staged(repo)
    assert r.returncode == 1 and "Traceback" not in r.stderr


def test_staged_passes_clean_change(repo):
    (repo / "app.py").write_text("# Updated earlier, already committed\nx = 1\ny = 2\n",
                                 encoding="utf-8")
    git(repo, "add", ".")
    assert staged(repo).returncode == 0


# --- helpers ------------------------------------------------------------------------

def test_lang():
    assert nc.lang("x/Dockerfile")[0] == ["#"]
    assert nc.lang("a.php")[0] == ["#", "//"]
    assert nc.lang("a.md") is None


def test_comment_of_trailing_outside_strings():
    toks = (["#"], False, False)
    assert nc.comment_of('x = "a # b"', *toks) is None
    assert nc.comment_of('x = "a"  # real', *toks) == ("real", 'x = "a" ')


@pytest.mark.parametrize("path,code", [
    ("a.go", "//go:build linux\npackage main\n"),
    ("a.go", "//go:generate stringer -type=Pill\n"),
    ("a.rb", "# rubocop:disable Metrics/AbcSize\ndef abc_size; end\n"),
    ("a.php", "// phpcs:ignore Generic.Files.LineLength\n$x = 1;\n"),
    ("a.ts", "// biome-ignore lint: generated file\nexport const lint = 1\n"),
])
def test_tool_directives_allowed(path, code):
    assert reasons(path, code) == []
