# nocomment

**No comment.** Stops the junk comments AI writes into your code.

You ask for a small fix. Your agent writes:

```python
# Added null check as requested
user = get_user(user_id)  # get user
if user is None:
    return None
# ... rest of the code remains the same ...
```

Three comments, zero information, and the last one just deleted your code.

nocomment is a Claude Code hook that catches these **before** they reach your file. Claude gets a short note, rewrites the edit without them, and you never see them.

Why a hook and not a rule in `CLAUDE.md`? Because rules don't hold. From [anthropics/claude-code#65961](https://github.com/anthropics/claude-code/issues/65961) (260+ upvotes, still open): "A clear, mandatory rule in CLAUDE.md does not reliably suppress it."

## Install

In Claude Code:

```
/plugin marketplace add Shadab8989/nocomment
/plugin install nocomment@nocomment
```

Or from a terminal:

```
claude plugin marketplace add Shadab8989/nocomment
claude plugin install nocomment@nocomment
```

Restart Claude Code. Needs **Python 3.9+** (`python3 --version` or `python --version`).

## What it blocks

| Junk | Example | Why it's junk |
|---|---|---|
| Talks about the chat | `# as requested`, `// per your request`, `# I've updated this` | Your teammates weren't in the chat. |
| Narrates the change | `# Added retry logic`, `// Fixed bug where...`, `# Now uses UTC` | History belongs in the commit message, not the code forever. |
| Repeats the code | `# import os` above `import os`, `x = load_config()  # load config` | The code already says it. |
| Placeholder | `# ... existing code ...`, `// rest of the file unchanged` | When the agent writes a whole file, this line **replaces your real code**. |

## What it leaves alone

- Comments that explain **why**: `# The bank API drops ~1% of calls, so retry with backoff`
- Comments that were already there. Only lines the edit **adds** are checked.
- `TODO`/`FIXME`, license headers, shebangs, tool directives (`# noqa`, `// eslint-disable`, `# type: ignore`, `//go:build`, `# rubocop:disable`), JSDoc `@param` lines, `### Section ###` banners.
- Non-code files: Markdown, JSON, plain text.
- Any line with `nocomment:keep` in it.

## Using Cursor, Codex, Copilot or another tool?

Use it as a git pre-commit check. The script is pinned to release `v0.1.0`, so what runs on your machine never changes unless you download it again. It checks only the lines you are about to commit:

```sh
curl -fsSL https://raw.githubusercontent.com/Shadab8989/nocomment/v0.1.0/hooks/nocomment.py -o .git/hooks/nocomment.py
cat > .git/hooks/pre-commit <<'EOF'
#!/bin/sh
for p in python3 python; do
  $p -c "" 2>/dev/null && exec $p .git/hooks/nocomment.py --staged
done
EOF
chmod +x .git/hooks/pre-commit
```

A commit that adds junk comments stops and lists them.

## How it works

- **Before every Write or Edit**, a `PreToolUse` hook compares the new text with the old, finds the comment lines being added (about 30 languages: `#`, `//`, `/* */`, `--`, `<!-- -->`), and checks them. If it finds junk, it blocks the edit and tells Claude which lines and why.
- **At session start**, it tells Claude the comment rules up front, so most junk is never written and few edits get blocked.
- One Python file, standard library only, nothing to install. If the hook itself crashes, it allows the edit and prints a warning, so a bug never locks you out.

## Honest limits

- It matches patterns. It catches the common junk, not every useless comment.
- It sometimes flags a fine comment. Measured on Python 3.12's own `Lib` folder (114,822 human-written comments, every line counted as new, which is the worst case), it flagged 0.46%. On the npm CLI folder (25,955 comments, mostly JavaScript) it flagged 0.29%. Most were short section labels and old change notes. Run it on your own code: `python scripts/false_positives.py <folder>`.
- When it wrongly flags a comment, Claude just rewords it (one extra step), or you add `nocomment:keep`.
- Python docstrings are not checked.
- It checks code written with Claude's Write and Edit tools. Code written through a shell command (`cat > file`, `Set-Content`) is not checked as it is written; the git pre-commit mode catches it when you commit.
- It only ever blocks. It never approves an action for you, never sends anything over the network, never changes your files, and adds nothing to your repo. A normal check takes under 0.1 seconds.
- On Windows, Claude Code runs hooks through Git Bash (it comes with Git for Windows). The hook tries `python3`, then `python`.

## Tests

```
pip install pytest
pytest -q
```

87 tests: every rule, the comments it must leave alone (including false positives found in Python's standard library), old vs new lines, the hook's JSON output, and real git repos for the pre-commit mode. CI runs them on Linux and Windows, Python 3.9 to 3.14.

## Contributing

Found junk it misses, or a good comment it blocks? Open an issue with the line and the language.

## License

MIT
