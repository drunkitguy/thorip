#!/usr/bin/env python3
"""Patch-series lint. Runs with no device, no toolchain and no Mesa tree."""

from __future__ import annotations

import io
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATCHES = os.path.join(REPO, "patches")

REQUIRED_HEADER_SECTIONS = [
    "PROBLEM", "MECHANISM", "RISK", "KILL-SWITCH", "HOW TO MEASURE",
    "VERIFIED-AGAINST-UPSTREAM",
]

# Words that, outside a HYPOTHESIS block, would be a fabricated measurement
# (STATUS W2). Matched against a number immediately followed by a unit.
FABRICATION_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|x\s+faster|fps|ms\b)", re.IGNORECASE)


def read_lines(path):
    with io.open(path, encoding="utf-8") as fh:
        return [ln.rstrip("\n") for ln in fh]


def strip_comments(lines):
    out = []
    for ln in lines:
        ln = ln.split("#", 1)[0].strip()
        if ln:
            out.append(ln)
    return out


class SeriesFiles(unittest.TestCase):
    def test_series_exists(self):
        self.assertTrue(os.path.isfile(os.path.join(PATCHES, "series")),
                        "patches/series must exist even when empty")
        self.assertTrue(os.path.isfile(os.path.join(PATCHES, "series.arms")),
                        "patches/series.arms must exist")

    def test_series_entries_exist_and_are_not_proposed(self):
        for entry in strip_comments(read_lines(os.path.join(PATCHES, "series"))):
            with self.subTest(entry=entry):
                self.assertFalse(
                    entry.endswith(".PROPOSED"),
                    "patches/series must never list a .PROPOSED patch: %s" % entry)
                self.assertTrue(
                    os.path.isfile(os.path.join(PATCHES, entry)),
                    "patches/series lists a file that does not exist: %s" % entry)

    def test_arms_entries_well_formed(self):
        seen_groups = {}
        for entry in strip_comments(read_lines(os.path.join(PATCHES, "series.arms"))):
            parts = entry.split()
            with self.subTest(entry=entry):
                self.assertEqual(
                    len(parts), 2,
                    "series.arms lines must be '<group> <filename>', got %r" % entry)
                group, fname = parts
                self.assertFalse(fname.endswith(".PROPOSED"),
                                 "series.arms must not list a .PROPOSED patch: %s" % fname)
                self.assertTrue(os.path.isfile(os.path.join(PATCHES, fname)),
                                "series.arms lists a missing file: %s" % fname)
                seen_groups.setdefault(group, []).append(fname)
        self.assertTrue(seen_groups, "series.arms should not be empty")

    def test_every_patch_file_is_listed(self):
        listed = set()
        for name in ("series", "series.arms"):
            for entry in strip_comments(read_lines(os.path.join(PATCHES, name))):
                listed.add(entry.split()[-1])
        on_disk = {f for f in os.listdir(PATCHES) if f.endswith(".patch")}
        orphans = sorted(on_disk - listed)
        self.assertEqual(
            orphans, [],
            "these .patch files are in patches/ but listed in no series file, so "
            "they can never be applied or reviewed: %s" % orphans)

    def test_numbering_is_gapless(self):
        """No holes in the numbering, so a lost patch file is obvious.

        A jump is allowed only at a hundreds boundary (...01), which is how the
        series is deliberately blocked: 01xx = driconf data arms, 02xx would be
        source-code patches.
        """
        nums = []
        for name in ("series", "series.arms"):
            for entry in strip_comments(read_lines(os.path.join(PATCHES, name))):
                nums.append(int(entry.split()[-1].split("-", 1)[0]))
        for f in os.listdir(PATCHES):
            if f.endswith(".PROPOSED"):
                nums.append(int(f.split("-", 1)[0]))
        nums = sorted(nums)
        self.assertEqual(len(nums), len(set(nums)),
                         "duplicate patch numbers: %s" % nums)
        for prev, cur in zip(nums, nums[1:]):
            if cur - prev == 1:
                continue
            self.assertEqual(
                cur % 100, 1,
                "patch numbering jumps from %04d to %04d, which is neither "
                "consecutive nor the start of a new hundreds block. Renumber, "
                "or start the new block at %d01." % (prev, cur, cur // 100))

    def test_filenames_match_convention(self):
        for f in sorted(os.listdir(PATCHES)):
            if not (f.endswith(".patch") or f.endswith(".PROPOSED")):
                continue
            with self.subTest(patch=f):
                self.assertRegex(
                    f, r"^\d{4}-[a-z0-9][a-z0-9-]*\.patch(\.PROPOSED)?$",
                    "patch filenames must be NNNN-short-name.patch"
                    " (optionally .PROPOSED): %s" % f)


class ArmExclusion(unittest.TestCase):
    """build.sh must refuse two arms BEFORE it needs a toolchain.

    Every arm inserts at the same anchor in 00-turnip-defaults.conf, so any two
    of them conflict textually. That was verified empirically for all 20 ordered
    pairs against a pristine checkout of the pinned SHA. The refusal therefore
    has to be unconditional, not per-group, and it has to happen early enough to
    be reachable on a host with no NDK, meson or ninja - which is what makes it
    testable here.
    """

    def build_sh(self):
        return os.path.join(REPO, "scripts", "build.sh")

    @unittest.skipIf(__import__("shutil").which("bash") is None,
                     "bash not available on this host")
    def test_two_arms_are_refused(self):
        import subprocess
        proc = subprocess.run(
            ["bash", self.build_sh(), "--with=0104", "--with=0105"],
            capture_output=True, text=True, cwd=REPO)
        combined = proc.stdout + proc.stderr
        self.assertNotEqual(
            proc.returncode, 0,
            "build.sh accepted two arms; they cannot both apply:\n" + combined)
        self.assertIn("only one --with=", combined,
                      "build.sh failed for the wrong reason. It must refuse two "
                      "arms explicitly, not fall over later in git am or on a "
                      "missing toolchain:\n" + combined)

    def test_refusal_precedes_toolchain_checks(self):
        """The guard must not depend on meson/ninja/NDK being installed.

        No bash needed: this reads build.sh as text. It used to carry a
        @skipIf(bash missing) decorator it did not need, so on a bash-less host
        the ordering assertion silently vanished (REVIEW.md R1-19).
        """
        build = io.open(self.build_sh(), encoding="utf-8").read()
        guard = build.find('only one --with=')
        prereq = build.find('log "checking prerequisites"')
        self.assertGreater(guard, 0, "the two-arm guard is missing")
        self.assertGreater(prereq, 0, "the prerequisite check is missing")
        self.assertLess(
            guard, prereq,
            "the two-arm refusal appears after the prerequisite checks, so it "
            "would be unreachable on a host without a toolchain")

    @unittest.skipIf(__import__("shutil").which("bash") is None,
                     "bash not available on this host")
    def test_baseline_rejects_arms(self):
        import subprocess
        proc = subprocess.run(
            ["bash", self.build_sh(), "--baseline", "--with=0102"],
            capture_output=True, text=True, cwd=REPO)
        combined = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0,
                            "--baseline must mean zero patches")
        self.assertIn("baseline", combined.lower())

    def test_group_column_is_documented_as_metadata_only(self):
        """Guard against the docs drifting back to the weaker claim."""
        arms = io.open(os.path.join(PATCHES, "series.arms"),
                       encoding="utf-8").read()
        self.assertIn("STRICTER THAN THE GROUPING", arms.upper(),
                      "patches/series.arms must state that the exclusion rule is "
                      "stricter than the group column, or a reader will assume "
                      "two arms from different groups can be combined")


class W3Backstop(unittest.TestCase):
    """The pre-image-blob gate that scripts/build.sh enforces at build time.

    Offline we cannot compare against a Mesa tree, so these assert the two
    properties the build-time check depends on: every patch declares a full-length
    pre-image blob for every path it touches, and every such path exists in the
    vendored manifest. Together they close the gap the PM found - the old anchor
    check covered exactly ONE file and held only because every patch happened to
    touch it, which stops being true the moment a multi-file C patch lands.
    """

    def patch_files(self):
        return sorted(f for f in os.listdir(PATCHES) if f.endswith(".patch"))

    def test_every_patch_declares_full_length_preimage_blobs(self):
        import subprocess, sys
        script = os.path.join(REPO, "scripts", "patch_paths.py")
        paths = [os.path.join(PATCHES, f) for f in self.patch_files()]
        proc = subprocess.run([sys.executable, script, "--check-full"] + paths,
                              capture_output=True, text=True)
        self.assertEqual(
            proc.returncode, 0,
            "every patch must carry full 40-char pre-image blobs so build.sh can "
            "assert them exactly; regenerate with 'git format-patch --full-index':\n"
            + proc.stdout + proc.stderr)

    def test_extractor_agrees_with_the_diff_headers(self):
        """Guard the extractor itself: its path list must equal a naive grep."""
        import subprocess, sys
        script = os.path.join(REPO, "scripts", "patch_paths.py")
        for f in self.patch_files():
            full = os.path.join(PATCHES, f)
            proc = subprocess.run([sys.executable, script, "--paths", full],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            extracted = sorted(x for x in proc.stdout.split() if x)
            body = io.open(full, encoding="utf-8", errors="replace").read()
            grepped = sorted(re.findall(r"(?m)^\+\+\+ b/(\S+)", body))
            with self.subTest(patch=f):
                self.assertEqual(
                    extracted, grepped,
                    "patch_paths.py and the +++ headers disagree about which "
                    "paths %s touches; the W3 gate would guard the wrong set" % f)

    def test_multi_file_patches_exist_so_the_gate_matters(self):
        """If this ever fails, the gate is untested by the corpus it guards."""
        import subprocess, sys
        script = os.path.join(REPO, "scripts", "patch_paths.py")
        counts = {}
        for f in self.patch_files():
            proc = subprocess.run(
                [sys.executable, script, "--paths", os.path.join(PATCHES, f)],
                capture_output=True, text=True)
            counts[f] = len([x for x in proc.stdout.split() if x])
        self.assertTrue(
            any(n > 1 for n in counts.values()),
            "no patch touches more than one file, so the multi-file W3 gate is "
            "unexercised by this corpus: %s" % counts)


class SourceCodeArms(unittest.TestCase):
    """Extra discipline for the 02xx C/C++ arms, which have never been compiled."""

    ANCHOR = "src/freedreno/vulkan/00-turnip-defaults.conf"

    def c_patches(self):
        out = []
        for f in sorted(os.listdir(PATCHES)):
            if not f.endswith(".patch"):
                continue
            body = io.open(os.path.join(PATCHES, f), encoding="utf-8",
                           errors="replace").read()
            if ("+++ b/" + self.ANCHOR) not in body:
                out.append((f, body))
        return out

    def test_source_arms_exist(self):
        self.assertTrue(self.c_patches(),
                        "expected at least one 02xx source-code arm")

    def test_each_source_arm_declares_it_was_not_compiled(self):
        """The risk section must say this explicitly, not reuse data boilerplate."""
        for f, body in self.c_patches():
            with self.subTest(patch=f):
                self.assertIn(
                    "NOT COMPILE-TESTED", body,
                    "%s changes source and must state NOT COMPILE-TESTED" % f)
                self.assertRegex(
                    body, r"(?i)never been compiled",
                    "%s must say in its RISK section that it has never been "
                    "compiled - a C patch carries strictly more risk than a data "
                    "patch and must not reuse the data-patch wording" % f)

    def test_source_arms_are_numbered_in_the_02xx_block(self):
        for f, _ in self.c_patches():
            with self.subTest(patch=f):
                self.assertTrue(
                    f.startswith("02"),
                    "source-code arms belong in the 02xx block; 01xx is reserved "
                    "for driconf data arms: %s" % f)

    def test_source_arms_are_never_in_the_default_series(self):
        listed = set()
        for entry in strip_comments(read_lines(os.path.join(PATCHES, "series"))):
            listed.add(entry.split()[-1])
        for f, _ in self.c_patches():
            with self.subTest(patch=f):
                self.assertNotIn(
                    f, listed,
                    "%s is source code that has never been compiled; it must "
                    "never be in the default series" % f)

    def test_killswitch_names_fit_the_android_property_budget(self):
        """A kill-switch whose property name is truncated is not a kill-switch."""
        for f, body in self.c_patches():
            for name in sorted(set(re.findall(r'"(THORIP_[A-Z0-9_]+)"', body))):
                key = ("mesa." + name).replace("_", ".").lower()
                worst = "vendor." + key
                with self.subTest(patch=f, option=name):
                    self.assertLessEqual(
                        len(worst), 31,
                        "%s uses %s, whose worst-case property form %r is %d "
                        "chars. bionic's PROP_NAME_MAX is 32, leaving 31 usable, "
                        "so this would be silently truncated and the switch would "
                        "not be reachable on Android. Shorten the name."
                        % (f, name, worst, len(worst)))


class PatchHeaders(unittest.TestCase):
    def patch_files(self):
        return [f for f in sorted(os.listdir(PATCHES))
                if f.endswith(".patch") or f.endswith(".PROPOSED")]

    def test_every_patch_documents_itself(self):
        for f in self.patch_files():
            body = io.open(os.path.join(PATCHES, f), encoding="utf-8",
                           errors="replace").read()
            for section in REQUIRED_HEADER_SECTIONS:
                with self.subTest(patch=f, section=section):
                    self.assertIn(
                        section, body,
                        "patch %s has no %s section; PROJECT_BRIEF sec.5 and STATUS "
                        "W6 require every patch to state it" % (f, section))

    def test_proposed_patches_are_conspicuously_marked(self):
        for f in self.patch_files():
            if not f.endswith(".PROPOSED"):
                continue
            body = io.open(os.path.join(PATCHES, f), encoding="utf-8",
                           errors="replace").read()
            with self.subTest(patch=f):
                self.assertIn("UNVERIFIED AGAINST UPSTREAM", body,
                              "%s must carry the UNVERIFIED AGAINST UPSTREAM "
                              "warning header" % f)

    def test_is_a_real_unified_diff(self):
        for f in self.patch_files():
            body = io.open(os.path.join(PATCHES, f), encoding="utf-8",
                           errors="replace").read()
            with self.subTest(patch=f):
                self.assertIn("--- a/", body, "%s has no '--- a/' header" % f)
                self.assertIn("+++ b/", body, "%s has no '+++ b/' header" % f)
                self.assertRegex(body, r"(?m)^@@ -\d+", "%s has no @@ hunk" % f)
                self.assertRegex(body, r"(?m)^Subject:",
                                 "%s is not in git-am mailbox format; build.sh "
                                 "applies with 'git am --3way'" % f)

    def test_touches_only_real_upstream_paths(self):
        """STATUS W3: every touched path must EXIST at the pinned SHA.

        This was a prefix check plus a five-entry denylist, which could not
        confirm a path exists — so a plausible-but-nonexistent file such as
        src/freedreno/vulkan/tu_tiling_heuristic.cc passed (REVIEW.md R1-24).
        W3 calls invented Mesa paths the highest-probability failure mode of this
        project, so the gate is now POSITIVE: membership in a vendored manifest
        of the real paths at the pinned SHA.

        What this still does NOT check: that the hunk context matches, or that
        the patch compiles. Only that the file exists upstream.
        """
        manifest = os.path.join(REPO, "config", "upstream-paths.txt")
        self.assertTrue(
            os.path.isfile(manifest),
            "config/upstream-paths.txt is missing. It is the W3 backstop; "
            "regenerate it with the git ls-tree command in its header.")

        # Compact format: one line per directory, "<dir> <basename> <basename>...".
        # Chosen so the manifest could widen to cover src/vulkan/runtime - which the
        # KGSL timeline arm needs - and still fit the project's 500-line limit. The
        # limit was respected by changing the format, not by exempting the file.
        real_paths, pinned_sha = set(), None
        for line in read_lines(manifest):
            line = line.strip()
            if line.startswith("MESA_COMMIT"):
                pinned_sha = line.split()[1]
            elif line and not line.startswith("#"):
                parts = line.split()
                directory, basenames = parts[0], parts[1:]
                self.assertTrue(basenames,
                                "manifest line for %r lists no files" % directory)
                for base in basenames:
                    real_paths.add("%s/%s" % (directory, base))
        # 671 paths at the current pin/scope; a much smaller number means the
        # manifest was truncated or regenerated with the wrong scope.
        self.assertGreater(len(real_paths), 500,
                           "the upstream path manifest looks truncated (%d entries)"
                           % len(real_paths))

        # The manifest must describe the SHA we actually build.
        env = io.open(os.path.join(REPO, "config", "BASELINE.env"),
                      encoding="utf-8").read()
        m = re.search(r'MESA_COMMIT="([0-9a-f]{40})"', env)
        self.assertIsNotNone(m, "could not read MESA_COMMIT from BASELINE.env")
        self.assertEqual(
            pinned_sha, m.group(1),
            "config/upstream-paths.txt was generated for %s but BASELINE.env "
            "pins %s. Regenerate the manifest after a re-pin."
            % (pinned_sha, m.group(1)))

        for f in self.patch_files():
            body = io.open(os.path.join(PATCHES, f), encoding="utf-8",
                           errors="replace").read()
            paths = re.findall(r"(?m)^\+\+\+ b/(\S+)", body)
            with self.subTest(patch=f):
                self.assertTrue(paths, "%s modifies no file" % f)
                for p in paths:
                    self.assertIn(
                        p, real_paths,
                        "%s touches %r, which does NOT exist at the pinned SHA "
                        "%s. Either the path is confabulated (STATUS W3) or the "
                        "manifest is stale." % (f, p, pinned_sha))

    def test_verified_block_names_every_touched_path(self):
        """The cheaper half of R1-24: the patch must own up to what it edits."""
        for f in self.patch_files():
            body = io.open(os.path.join(PATCHES, f), encoding="utf-8",
                           errors="replace").read()
            paths = set(re.findall(r"(?m)^\+\+\+ b/(\S+)", body))
            idx = body.find("VERIFIED-AGAINST-UPSTREAM")
            with self.subTest(patch=f):
                self.assertGreater(idx, 0, "%s has no VERIFIED block" % f)
                block = body[idx:]
                for p in paths:
                    self.assertIn(
                        p, block,
                        "%s edits %r but its VERIFIED-AGAINST-UPSTREAM block "
                        "never names that path, so a reader cannot tell which "
                        "file was actually anchored" % (f, p))

    def test_no_unqualified_performance_numbers(self):
        """STATUS W2: a number with a perf unit must sit under HYPOTHESIS."""
        for f in self.patch_files():
            lines = read_lines(os.path.join(PATCHES, f))
            in_hypothesis = False
            for i, ln in enumerate(lines, 1):
                if "HYPOTHESIS (unmeasured)" in ln:
                    in_hypothesis = True
                    continue
                # A blank line ends the hypothesis block only if the next
                # non-blank line is left-aligned prose (a new section).
                if in_hypothesis and ln and not ln.startswith((" ", "\t", "+", "-")):
                    in_hypothesis = False
                if in_hypothesis:
                    continue
                # Diff context/metadata lines and known-safe references.
                if ln.startswith(("index ", "@@", "From ", "Date:", "diff --git")):
                    continue
                m = FABRICATION_RE.search(ln)
                if m:
                    # "25 ms" and "> 25 ms" are threshold definitions from the
                    # measurement protocol, not claimed results.
                    if re.search(r"(?:>|over|above|below|under|than)\s*\d+\s*ms", ln, re.I):
                        continue
                    if re.search(r"\b(?:PROP_NAME_MAX|chars?|characters|bytes)\b", ln, re.I):
                        continue
                    self.fail(
                        "%s:%d states %r outside a 'HYPOTHESIS (unmeasured)' "
                        "block. STATUS W2 forbids unmeasured performance "
                        "numbers.\n    %s" % (f, i, m.group(0), ln.strip()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
