"""Worst-case false-positive check: treat every line of a code folder as newly added.

    python scripts/false_positives.py /path/to/human-written/code

Prints how many comments nocomment would flag, by reason, with every flagged line.
"""
import collections
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
import nocomment as nc  # noqa: E402

sys.stdout.reconfigure(errors="replace")
root = sys.argv[1]
comments, hits = 0, collections.defaultdict(list)
for folder, _, files in os.walk(root):
    for name in files:
        path = os.path.join(folder, name)
        kind = nc.lang(path)
        if not kind:
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read()
        comments += sum(1 for l in text.splitlines() if (c := nc.comment_of(l, *kind)) and c[0])
        for line, why in nc.findings(path, text):
            hits[why].append("%s | %s" % (os.path.relpath(path, root), line))

flagged = sum(len(v) for v in hits.values())
print("%d comments, %d flagged (%.2f%%)" % (comments, flagged, 100.0 * flagged / max(comments, 1)))
for why, lines in hits.items():
    print("\n%s: %d" % (why, len(lines)))
    print("\n".join("  " + l for l in lines))
