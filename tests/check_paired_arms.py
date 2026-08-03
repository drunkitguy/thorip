#!/usr/bin/env python3
"""Assert that two paired arm patches differ only by a documented single token.

REVIEW.md R7-32. Arm 0203 is arm 0201 with one compiled-in default flipped from
false to true, and that equality is the entire justification for 0203 existing: it
is what makes the A1-versus-B comparison a measurement of the sync implementation
rather than of an unknown mixture of changes.

Nothing enforced it. Upstream MR !39751 is still under review, so the likeliest
future edit is "the MR was revised, regenerate 0201" - after which 0203 keeps the
old 56 KB and A1-versus-B silently measures the MR revision as well. Both patches
would still apply and both blob gates would still pass, because each patch is
internally consistent. Same defect class as R1-5 (the reference profile drifting
from the patches it mirrored).

scripts/regen-kgsl-arms.sh makes divergence impossible by construction by emitting
both arms from one code path. This check is the second layer: a generator cannot
stop someone hand-editing a patch afterwards.

Method: take each patch's diff body, keep only added and removed content lines,
drop comment-only added lines (the variant comments are legitimately different and
are the documented exception), and require that what remains is identical except
for exactly one added line on each side, differing only in the default token.

Usage:
  check_paired_arms.py <patch-a> <patch-b> [--token-a false --token-b true]
"""

from __future__ import annotations

import argparse
import io
import os
import sys
from collections import Counter


def diff_body(path: str) -> tuple[list[str], list[str]]:
    """Return (added, removed) content lines from the patch's diff body."""
    text = io.open(path, encoding="utf-8", errors="replace").read()
    try:
        start = text.index("diff --git")
    except ValueError:
        raise SystemExit("FAIL: %s has no diff body" % os.path.basename(path))
    added, removed = [], []
    for line in text[start:].split("\n"):
        if line.startswith("+++") or line.startswith("---"):
            continue          # file headers, not content
        if line.startswith("+"):
            added.append(line[1:])
        elif line.startswith("-"):
            removed.append(line[1:])
    return added, removed


def is_comment_only(line: str) -> bool:
    """True for a C/C++ comment-only line, which the variants may legitimately
    differ on. Deliberately conservative: a line with code before the comment is
    NOT treated as a comment, so a real change cannot hide behind a trailing one.
    """
    s = line.strip()
    if not s:
        return True
    return s.startswith("*") or s.startswith("/*") or s.startswith("//")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("patch_a")
    ap.add_argument("patch_b")
    ap.add_argument("--token-a", default="false")
    ap.add_argument("--token-b", default="true")
    args = ap.parse_args(argv)

    a_add, a_rem = diff_body(args.patch_a)
    b_add, b_rem = diff_body(args.patch_b)
    name_a = os.path.basename(args.patch_a)
    name_b = os.path.basename(args.patch_b)
    problems: list[str] = []

    # Removed lines must match exactly: both arms delete the same upstream code.
    if Counter(a_rem) != Counter(b_rem):
        ca, cb = Counter(a_rem), Counter(b_rem)
        problems.append(
            "the two arms REMOVE different upstream lines, so they are not the "
            "same patch. Only in %s: %r. Only in %s: %r."
            % (name_a, sorted((ca - cb).elements())[:5],
               name_b, sorted((cb - ca).elements())[:5]))

    fa = Counter(l for l in a_add if not is_comment_only(l))
    fb = Counter(l for l in b_add if not is_comment_only(l))
    only_a = sorted((fa - fb).elements())
    only_b = sorted((fb - fa).elements())

    if len(only_a) != 1 or len(only_b) != 1:
        problems.append(
            "expected exactly ONE differing non-comment added line per side, got "
            "%d in %s and %d in %s. The arms have drifted - most likely one was "
            "regenerated without the other.\n  only in %s: %s\n  only in %s: %s"
            % (len(only_a), name_a, len(only_b), name_b,
               name_a, "\n    ".join(only_a[:6]) or "(none)",
               name_b, "\n    ".join(only_b[:6]) or "(none)"))
    else:
        la, lb = only_a[0], only_b[0]
        # The one permitted difference: same line, one token apart.
        if la.replace(args.token_a, args.token_b, 1) != lb:
            problems.append(
                "the single differing line is not the documented %r -> %r token "
                "swap:\n  %s: %s\n  %s: %s"
                % (args.token_a, args.token_b, name_a, la.strip(), name_b, lb.strip()))
        elif args.token_a not in la or args.token_b not in lb:
            problems.append(
                "the differing line does not carry the expected tokens:\n"
                "  %s: %s\n  %s: %s" % (name_a, la.strip(), name_b, lb.strip()))

    if problems:
        for p in problems:
            print("FAIL: %s" % p, file=sys.stderr)
        print("FAIL: regenerate BOTH arms with scripts/regen-kgsl-arms.sh, which "
              "emits them from one code path so this cannot happen.",
              file=sys.stderr)
        return 1

    print("OK: %s and %s are identical except the documented %s -> %s default "
          "(%d shared added lines, %d shared removed lines)"
          % (name_a, name_b, args.token_a, args.token_b, sum(fa.values()),
             sum(Counter(a_rem).values())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
