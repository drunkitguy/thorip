#!/usr/bin/env python3
"""Extract (path, pre-image blob) pairs from a git-format-patch file.

This is the W3 backstop's single source of truth. Both scripts/build.sh and
tests/test_series.py read patches through it, so the build-time gate and the
offline gate cannot disagree about what a patch claims to touch.

WHY THIS EXISTS. The anchor-blob assertion in build.sh used to cover exactly ONE
file, MESA_ANCHOR_BLOB, and the offline path gate checked membership in
config/upstream-paths.txt. That combination held only because every patch happened
to touch that one blob-asserted file. A multi-file patch - which every C patch is
- would have had its second, third and fourth paths asserted by nothing but the
path manifest, so an invented-but-plausible path with a confabulated hunk would
have reached `git am` unchallenged and W3 would have fallen back to reviewer
eyeballs. STATUS W3 calls invented Mesa paths the highest-probability failure mode
of this project, so that gap had to close before any C landed.

Patches are generated with `git format-patch --full-index`, so every diff header
carries the exact 40-character pre-image blob:

    diff --git a/src/freedreno/vulkan/tu_autotune.cc b/src/freedreno/vulkan/tu_autotune.cc
    index <40-char pre>..<40-char post> 100644

build.sh asserts `git rev-parse HEAD:<path>` equals <pre> for EVERY path in
EVERY patch it is about to apply. A confabulated path fails because rev-parse
cannot resolve it; a real path whose content the patch author guessed at fails
because the blob differs. Neither failure depends on a human noticing.

TWO LAYERS, AND YOU NEED BOTH. The blob gate alone does NOT catch a confabulated
NEW file: a new file legitimately has no upstream blob, so `want == "NEW"` passes
by construction and build.sh only checks the path is absent upstream - which a
made-up path also satisfies. What closes that hole is the offline membership test
in tests/test_series.py, which requires every touched path to appear in
config/upstream-paths.txt. The reviewer verified both layers adversarially
(confabulated modified path, confabulated new file, and a blob altered by one hex
digit were all rejected).

NOTE FOR PATCH AUTHORS, so nobody fights the gate blindly: because membership in
config/upstream-paths.txt is required, **adding a genuinely new file to the Mesa
tree will FAIL the offline test until that manifest is regenerated** to include it.
That is deliberate, not a bug - creating a file is exactly the operation `git am`
cannot distinguish from confabulation, so it should require a conscious, committed
act. Regenerate with the git ls-tree command in the manifest's own header, and note
that the manifest's scope is bounded, so a path outside those directories needs the
scope widened as well.

Usage:
  patch_paths.py <patch>...            # "<blob> <path>" per line, per patch
  patch_paths.py --paths <patch>...    # paths only
  patch_paths.py --check-full <patch>... # verify every index line is full-length
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys

DIFF_RE = re.compile(r"^diff --git a/(?P<a>\S+) b/(?P<b>\S+)$")
INDEX_RE = re.compile(r"^index (?P<pre>[0-9a-f]+)\.\.(?P<post>[0-9a-f]+)(?: |$)")
NEW_FILE_RE = re.compile(r"^new file mode ")
DELETED_FILE_RE = re.compile(r"^deleted file mode ")


class PatchParseError(Exception):
    pass


def parse(patch_path: str):
    """Yield dicts: path, pre, post, is_new, is_deleted - one per touched file."""
    entries = []
    cur = None
    with io.open(patch_path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            m = DIFF_RE.match(line)
            if m:
                if cur is not None:
                    entries.append(cur)
                # A rename would make a != b; we do not generate those and the
                # gate should not silently accept one.
                if m.group("a") != m.group("b"):
                    raise PatchParseError(
                        "%s renames %s -> %s; the W3 gate does not handle renames"
                        % (os.path.basename(patch_path), m.group("a"), m.group("b")))
                cur = {"path": m.group("a"), "pre": None, "post": None,
                       "is_new": False, "is_deleted": False}
                continue
            if cur is None:
                continue
            if NEW_FILE_RE.match(line):
                cur["is_new"] = True
            elif DELETED_FILE_RE.match(line):
                cur["is_deleted"] = True
            else:
                mi = INDEX_RE.match(line)
                if mi and cur["pre"] is None:
                    cur["pre"] = mi.group("pre")
                    cur["post"] = mi.group("post")
    if cur is not None:
        entries.append(cur)

    if not entries:
        raise PatchParseError("%s contains no 'diff --git' header"
                              % os.path.basename(patch_path))
    for e in entries:
        if e["pre"] is None:
            raise PatchParseError(
                "%s has no 'index' line for %s, so its pre-image blob cannot be "
                "asserted" % (os.path.basename(patch_path), e["path"]))
    return entries


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("patches", nargs="+")
    ap.add_argument("--paths", action="store_true", help="print paths only")
    ap.add_argument("--check-full", action="store_true",
                    help="require full 40-char index hashes; exit 1 otherwise")
    args = ap.parse_args(argv)

    rc = 0
    for path in args.patches:
        try:
            entries = parse(path)
        except (OSError, PatchParseError) as exc:
            print("FAIL: %s" % exc, file=sys.stderr)
            rc = 1
            continue
        for e in entries:
            if args.check_full:
                # A new file has an all-zero pre-image; that is legitimate.
                if not e["is_new"] and len(e["pre"]) != 40:
                    print("FAIL: %s: index line for %s is abbreviated (%r). "
                          "Regenerate with 'git format-patch --full-index' or the "
                          "pre-image blob cannot be asserted exactly."
                          % (os.path.basename(path), e["path"], e["pre"]),
                          file=sys.stderr)
                    rc = 1
                continue
            if args.paths:
                print(e["path"])
            else:
                marker = "NEW" if e["is_new"] else e["pre"]
                print("%s %s" % (marker, e["path"]))
    if args.check_full and rc == 0:
        print("OK: every touched path carries a full-length pre-image blob")
    return rc


if __name__ == "__main__":
    sys.exit(main())
