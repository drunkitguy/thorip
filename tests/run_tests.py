#!/usr/bin/env python3
"""thorip offline validation harness.

Runs everything that can be checked WITHOUT an AYN Thor Pro, without an Android
NDK and without a Mesa tree. That is the only kind of validation this project can
honestly perform on its own, so it is worth making it thorough.

  python tests/run_tests.py            run every check
  python tests/run_tests.py -v         verbose
  python tests/run_tests.py --list     list what would run

Covered:
  * patch-series lint: every entry exists, no .PROPOSED in a series file, no
    orphan patch files, gapless numbering, filename convention, required header
    sections, real unified-diff structure, no invented Mesa paths, no unqualified
    performance numbers
  * pin consistency: BASELINE.env internally coherent and in agreement with
    scripts/Dockerfile and the config templates
  * artifact validators: elfcheck.py accepts a correct aarch64 object and
    rejects wrong arch / renamed soname / missing soname / missing ICD export /
    32-bit / non-ELF, using synthetic ELF fixtures
  * meta.json generation: valid JSON, required keys, numeric types, and quoting
  * driconf XML: well-formedness, DTD-legal attributes, declared option names
    checked against a vendored copy of tu_drirc_gen.py's declarations, and a
    warning on match keys whose Android behaviour is unproven
  * shell scripts: package/validate-package/ab-test behaviour, build.sh argument
    guards, and profile-vs-patch fidelity
  * upstream paths: every patched path must exist in config/upstream-paths.txt,
    a manifest vendored from the pinned SHA
  * shell syntax: every scripts/*.sh parses (bash -n) when bash is available

NOT covered, and it cannot be: whether the driver compiles, whether it loads,
whether it renders correctly, or whether it is faster. Only a device owner
following docs/TUNING.md can establish any of that.
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

if HERE not in sys.path:
    sys.path.insert(0, HERE)

# Canonical root-file allowlist lives in test_publication (see RepoLayout below for
# why it is imported rather than copied).
from test_publication import ALLOWED_ROOT_FILES as _ALLOWED_ROOT_FILES  # noqa: E402

TEST_MODULES = ["test_series", "test_pins", "test_artifacts", "test_scripts",
                "test_paired", "test_publication"]


class ShellSyntax(unittest.TestCase):
    """`bash -n` every shell script. Cheap, and catches most typos."""

    @unittest.skipIf(shutil.which("bash") is None,
                     "bash not available on this host")
    def test_shell_scripts_parse(self):
        scripts = sorted(glob.glob(os.path.join(REPO, "scripts", "*.sh")) +
                         glob.glob(os.path.join(REPO, "scripts", "lib", "*.sh")))
        self.assertTrue(scripts, "no shell scripts found under scripts/")
        for path in scripts:
            with self.subTest(script=os.path.relpath(path, REPO)):
                proc = subprocess.run(["bash", "-n", path],
                                      capture_output=True, text=True)
                self.assertEqual(
                    proc.returncode, 0,
                    "bash -n failed for %s:\n%s"
                    % (os.path.relpath(path, REPO), proc.stderr))

    def test_scripts_use_strict_mode(self):
        for path in sorted(glob.glob(os.path.join(REPO, "scripts", "*.sh"))):
            with self.subTest(script=os.path.basename(path)):
                text = open(path, encoding="utf-8").read()
                self.assertIn("set -euo pipefail", text,
                              "%s must use 'set -euo pipefail'"
                              % os.path.basename(path))

    def test_no_silenced_patch_application(self):
        """Policy: a patch that does not apply is a build failure, never a warning."""
        build = open(os.path.join(REPO, "scripts", "build.sh"),
                     encoding="utf-8").read()
        for line in build.splitlines():
            if "git am" in line or "git apply" in line:
                self.assertNotIn(
                    "|| true", line,
                    "patch application must never be suppressed with '|| true': %s"
                    % line.strip())


class PythonSyntax(unittest.TestCase):
    def test_python_files_compile(self):
        import py_compile
        import tempfile
        targets = sorted(glob.glob(os.path.join(REPO, "scripts", "*.py")) +
                         glob.glob(os.path.join(HERE, "*.py")))
        self.assertTrue(targets)
        # cfile must be a real path: os.devnull is rejected on Windows.
        with tempfile.TemporaryDirectory() as tmp:
            for i, path in enumerate(targets):
                with self.subTest(file=os.path.relpath(path, REPO)):
                    try:
                        py_compile.compile(
                            path, cfile=os.path.join(tmp, "c%d.pyc" % i),
                            doraise=True)
                    except py_compile.PyCompileError as exc:
                        self.fail(str(exc))


class RepoLayout(unittest.TestCase):
    """STATUS W8: nothing but the sanctioned directories in the repo root.

    ALLOWED_DIRS is PROJECT_BRIEF section 7's six directories plus .claude and git
    metadata, and nothing more. It once also listed "out"/".work", added in the same
    change that made build artifacts land in the root - the gate widened to permit
    what it forbids (REVIEW.md R1-23, now STATUS W11). Artifacts default outside the
    repo instead; see scripts/build.sh OUT_ROOT / WORK_ROOT. This list changes only
    by human escalation (E5), never by an agent editing it to pass a test.
    """

    ALLOWED_DIRS = {"docs", "patches", "scripts", "config", "src", "tests",
                    ".claude", ".git"}

    # HUMAN-AUTHORISED (E5) amendment to brief section 7 for publication, not an
    # agent widening a guard (W11). Imported, never redefined: the canonical sets
    # and the full rationale live in tests/test_publication.py, beside the tests
    # that enforce them. A copy here would be two artifacts that must agree with
    # only one checked - the shape behind R1-5, R5-30 and R7-32.
    ALLOWED_ROOT_FILES = _ALLOWED_ROOT_FILES

    def test_root_contains_no_stray_files(self):
        """Assert the repo root contains no FILES. Directories are NOT checked
        here - test_root_contains_no_unexpected_dirs does that, separately.

        The docstring used to claim this test enforced "only the sanctioned
        directories" while it filtered on `not os.path.isdir(...)`, i.e. it
        asserted something narrower than it said (REVIEW.md R1-23).

        The two causes are reported separately.

        Zero-byte junk in the root is almost always ENVIRONMENT NOISE, not
        something an agent authored: a broken tool hook that shells out through
        cmd.exe turns '>' and ')' in tool text into redirections, creating
        0-byte files named after whatever followed them. Names like '25' (from
        "frames > 25 ms") or 'drirc.options)' are that, not a mistake in this
        repo. Non-empty files in the root are a genuine layout violation.

        Both still fail - root must be clean either way - but the message tells
        the next reader which problem they have.
        """
        stray = [name for name in sorted(os.listdir(REPO))
                 if not os.path.isdir(os.path.join(REPO, name))
                 and not name.startswith(".git")
                 and name not in self.ALLOWED_ROOT_FILES]
        if not stray:
            return

        empty, nonempty = [], []
        for name in stray:
            try:
                size = os.path.getsize(os.path.join(REPO, name))
            except OSError:
                size = -1
            (empty if size == 0 else nonempty).append(name)

        msg = ["STATUS W8: the repo root must contain only the sanctioned "
               "directories."]
        if nonempty:
            msg.append("")
            msg.append("REAL VIOLATION - non-empty file(s) authored in the root: %s"
                       % nonempty)
            msg.append("Move each to its owning directory (Dockerfile -> scripts/, "
                       "meta.json template -> config/, notes -> docs/).")
        if empty:
            msg.append("")
            msg.append("LIKELY ENVIRONMENT NOISE - zero-byte file(s): %s" % empty)
            msg.append("These are typically created by a failing tool hook that "
                       "pipes tool text through cmd.exe, where '>' and ')' are "
                       "redirection metacharacters. They are not authored content.")
            msg.append("Safe to delete. If they keep reappearing, the cause is "
                       "the hook configuration, not this repo - report it rather "
                       "than chasing the files.")
        self.fail("\n".join(msg))

    def test_root_contains_no_unexpected_dirs(self):
        unexpected = [name for name in sorted(os.listdir(REPO))
                      if os.path.isdir(os.path.join(REPO, name))
                      and name not in self.ALLOWED_DIRS]
        self.assertEqual(unexpected, [],
                         "unexpected directory in repo root: %s" % unexpected)

    def test_files_stay_under_500_lines(self):
        offenders = []
        for pattern in ("scripts/*.sh", "scripts/lib/*.sh", "scripts/*.py",
                        "scripts/*.ps1", "tests/*.py", "config/*",
                        "docs/INSTALL.md", "docs/TUNING.md"):
            for path in glob.glob(os.path.join(REPO, pattern)):
                if not os.path.isfile(path):
                    continue
                with open(path, encoding="utf-8", errors="replace") as fh:
                    n = sum(1 for _ in fh)
                if n > 500:
                    offenders.append("%s (%d lines)"
                                     % (os.path.relpath(path, REPO), n))
        self.assertEqual(offenders, [],
                         "files must stay under 500 lines: %s" % offenders)


class DocHygiene(unittest.TestCase):
    """STATUS W2 / D7: no fabricated benchmark claims in the docs we own."""

    OWNED = ["docs/INSTALL.md", "docs/TUNING.md", "tests/on-device-smoke.md",
             "config/thorip-eden.conf", "patches/series", "patches/series.arms"]

    # Patterns that are a performance CLAIM rather than a threshold or a
    # protocol parameter. Thresholds ("frames over 25 ms", "battery >= 80%") are
    # deliberately not matched.
    CLAIM_PATTERNS = [
        r"\b\d+(?:\.\d+)?\s*(?:x|times)\s+(?:faster|slower|speedup)",
        r"\b\d+(?:\.\d+)?\s*%\s*(?:faster|slower|uplift|gain|improvement|boost)",
        r"\b(?:uplift|speedup)\s+of\s+\d+",
        r"\b\d+(?:\.\d+)?\s*fps\s+(?:gain|increase|more|better|uplift)",
        r"\bgains?\s+of\s+\d+",
        r"\bup\s+to\s+\d+(?:\.\d+)?\s*(?:%|fps)",
    ]

    # STATUS W2 forbids more than numbers: it also forbids "comparative language
    # ('smoother', 'reduces stutter') stated in past tense or indicative mood".
    # No number-based pattern can catch that, so these match the bare assertion.
    # A line carrying a HEDGE is exempt, because the conditional forms this repo
    # actually uses ("may reduce", "could be smoother") are explicitly allowed.
    #
    # This half was reported FIXED in round 1 but never landed - a scripted edit
    # matched nothing and failed silently, and the reviewer caught it by appending
    # "Arm 0104 reduces stutter and is faster on a740." to TUNING.md and watching
    # the suite stay green. Hence test_indicative_patterns_actually_fire below:
    # the patterns are now self-tested, so this cannot silently regress again.
    INDICATIVE_PATTERNS = [
        r"\bis\s+(?:faster|smoother|quicker)\b",
        r"\b(?:was|were)\s+(?:faster|smoother|quicker)\b",
        r"\breduces\s+(?:stutter|stuttering|frametime|frametimes|latency|jitter)\b",
        r"\bimproves\s+(?:performance|frametime|frametimes|fps|smoothness)\b",
        r"\b(?:less|fewer)\s+stutter\w*\b",
        r"\bfeels\s+(?:smoother|faster)\b",
        r"\bfixes\s+(?:stutter|stuttering|performance)\b",
        r"\bruns\s+(?:faster|smoother)\b",
        r"\beliminates\s+(?:stutter|stuttering|hitches)\b",
    ]

    # A hedge exempts an indicative match only when it appears BEFORE the match,
    # i.e. in a position where it can actually modify the claim.
    #
    # This was originally checked against the whole line, which let a fabrication
    # shield itself with a trailing disclaimer - and those are the likelier forms,
    # because someone committing a W2 violation under motivated reasoning writes
    # the disclaimer in the same sentence (REVIEW.md R3-29). All four of the
    # reviewer's adversarial strings escaped:
    #   "Arm 0104 is faster, and it does not regress battery."
    #   "Arm 0105 reduces stutter if you enable it."
    #   "This runs faster than upstream; we never measured otherwise."
    #   "Arm 0106 improves performance, though that is not a magnitude claim."
    # They are all in must_catch below now, so the scoping cannot regress.
    #
    # "not ", "never", "claim" and "if " were dropped: they are negations and
    # conditionals that say nothing about whether the comparative is asserted,
    # and they were the words doing the shielding. Positional scoping replaces
    # them.
    # Because POSITION now does the work, the word list can be generous: a
    # negation or denial is a legitimate hedge when it comes BEFORE the
    # comparative ("Nothing here claims thorip is faster") and does nothing when
    # it comes after ("is faster, and it does not regress battery"). The original
    # whole-line check could not tell those apart, which is what made the
    # trailing-disclaimer forms escape.
    #
    # Matched on WORD BOUNDARIES, not as substrings, so "Note: arm 0104 is
    # faster." is not excused by "not" hiding inside "Note".
    HEDGES = (
        "may", "might", "could", "would", "should", "whether",
        "hypothesis", "hypotheses", "unmeasured", "predict", "predicts",
        "predicted", "expect", "expects", "expected", "unknown",
        "forbid", "forbids", "assert", "asserts", "asserting",
        "not", "never", "nothing", "no", "none", "cannot", "without",
        "claim", "claims", "false", "unproven", "w2",
    )

    _HEDGE_RE = None

    @classmethod
    def _hedged_before(cls, line, match_start):
        """True if a hedge precedes the match, so it can modify the claim."""
        import re
        if cls._HEDGE_RE is None:
            cls._HEDGE_RE = re.compile(
                r"\b(?:%s)\b" % "|".join(sorted(cls.HEDGES, key=len, reverse=True)),
                re.IGNORECASE)
        return bool(cls._HEDGE_RE.search(line[:match_start]))

    def test_owned_docs_all_exist(self):
        """The D7 gate must not pass vacuously.

        test_no_performance_claims used to `continue` past a missing file, so
        renaming or deleting docs/TUNING.md turned the whole hygiene gate green
        with nothing checked (REVIEW.md R1-11).
        """
        for rel in self.OWNED:
            with self.subTest(path=rel):
                self.assertTrue(
                    os.path.isfile(os.path.join(REPO, rel)),
                    "%s is listed as a coder-owned document that the D7 hygiene "
                    "gate scans, but it does not exist. Either restore it or "
                    "remove it from OWNED - do not let the gate skip it." % rel)

    def test_no_performance_claims(self):
        import re
        compiled = [re.compile(p, re.IGNORECASE) for p in self.CLAIM_PATTERNS]
        for rel in self.OWNED:
            path = os.path.join(REPO, rel)
            self.assertTrue(os.path.isfile(path),
                            "%s is missing; see test_owned_docs_all_exist" % rel)
            with open(path, encoding="utf-8") as fh:
                for lineno, line in enumerate(fh, 1):
                    for rx in compiled:
                        m = rx.search(line)
                        if m:
                            self.fail(
                                "%s:%d contains what reads as a measured "
                                "performance claim (%r). Zero measurements "
                                "exist; rewrite as a HYPOTHESIS block with "
                                "direction only.\n    %s"
                                % (rel, lineno, m.group(0), line.strip()))

    def test_tuning_marks_everything_unmeasured(self):
        path = os.path.join(REPO, "docs", "TUNING.md")
        text = open(path, encoding="utf-8").read()
        self.assertIn("unmeasured", text)
        # The status table must not claim any item has been measured.
        for line in text.splitlines():
            if line.startswith("| B") and line.count("|") >= 6:
                cells = [c.strip() for c in line.strip("|").split("|")]
                with self.subTest(row=cells[0]):
                    self.assertEqual(
                        cells[-1], "unmeasured",
                        "backlog row %r claims measurement status %r, but no "
                        "measurement exists" % (cells[0], cells[-1]))

    def test_no_indicative_mood_comparatives(self):
        """STATUS W2's second clause, which numbers alone cannot police."""
        import re
        compiled = [re.compile(p, re.IGNORECASE) for p in self.INDICATIVE_PATTERNS]
        for rel in self.OWNED:
            path = os.path.join(REPO, rel)
            self.assertTrue(os.path.isfile(path), "%s is missing" % rel)
            with open(path, encoding="utf-8") as fh:
                for lineno, line in enumerate(fh, 1):
                    for rx in compiled:
                        m = rx.search(line)
                        if m and not self._hedged_before(line, m.start()):
                            self.fail(
                                "%s:%d states %r in the indicative mood, with no "
                                "hedge on the line. STATUS W2 forbids comparative "
                                "language asserted as fact; zero measurements "
                                "exist. Rewrite as a HYPOTHESIS with a hedged "
                                "verb.\n    %s" % (rel, lineno, m.group(0),
                                                   line.strip()))

    def test_indicative_patterns_actually_fire(self):
        """Self-test the gate. Requested by the reviewer after this half of
        R1-11 silently failed to land once already.

        Feeds known-bad strings through the compiled patterns and asserts each
        is caught, then feeds the hedged equivalents and asserts none is. Without
        this, an empty or broken pattern list looks identical to a clean repo.
        """
        import re
        compiled = [re.compile(p, re.IGNORECASE) for p in self.INDICATIVE_PATTERNS]

        def caught(text):
            for rx in compiled:
                m = rx.search(text)
                if m and not self._hedged_before(text, m.start()):
                    return True
            return False

        must_catch = [
            "Arm 0104 reduces stutter and is faster on a740.",
            "This build is smoother in the Depths.",
            "The GMEM arm was faster in dense foliage.",
            "Enabling LRZ improves frametime.",
            "There is less stuttering with concurrent binning.",
            "It feels smoother at 120 Hz.",
            "This fixes stutter in shrine interiors.",
            "TOTK runs faster with this driver.",
            "Arm 0105 eliminates hitches.",
            # The four shielded forms that escaped the whole-line hedge check
            # (REVIEW.md R3-29). A trailing disclaimer must not launder a claim,
            # and these are the likelier forms in practice, because someone
            # writing a W2 violation under motivated reasoning puts the
            # disclaimer in the same sentence.
            "Arm 0104 is faster, and it does not regress battery.",
            "Arm 0105 reduces stutter if you enable it.",
            "This runs faster than upstream; we never measured otherwise.",
            "Arm 0106 improves performance, though that is not a magnitude claim.",
        ]
        for text in must_catch:
            with self.subTest(bad=text):
                self.assertTrue(
                    caught(text),
                    "the indicative-mood gate FAILED to catch %r. The pattern "
                    "list is broken or empty - which is exactly the silent "
                    "regression this test exists to prevent." % text)

        must_allow = [
            "This may reduce stutter; direction only, magnitude not predicted.",
            "Predicted direction: it could be smoother, which is unmeasured.",
            "STATUS W2 forbids saying a build is faster without measuring it.",
            "Report the count of frames over 25 ms and the p99.9 frametime.",
            "It might improve frametime, or might not; the sign is unknown.",
            "0102 is expected to be the losing arm on thermals.",
            # Hedge genuinely precedes and modifies the comparative.
            "A patch must not assert that it is faster before measuring.",
            "Whether it reduces stutter is unknown until a device owner reports.",
            "HYPOTHESIS (unmeasured): it improves frametime in dense foliage.",
            "We do not claim this runs faster than upstream.",
            # A DENIAL is not a claim. This exact sentence lives in
            # docs/INSTALL.md and the first cut of the R3-29 fix flagged it,
            # which is how the word list ended up positional rather than
            # negation-free.
            "Nothing here claims thorip is faster than upstream Turnip.",
            "No arm is faster until a device owner measures it.",
        ]
        # And the substring trap that word-boundary matching closes: "not"
        # hiding inside "Note" must NOT excuse a real claim.
        self.assertTrue(
            caught("Note: arm 0104 is faster."),
            "a hedge must match on word boundaries; 'not' inside 'Note' must "
            "not excuse an indicative claim")
        for text in must_allow:
            with self.subTest(good=text):
                self.assertFalse(
                    caught(text),
                    "the gate wrongly flagged legitimate hedged prose: %r" % text)

    def test_hypothesis_blocks_are_labelled(self):
        """Any predicted direction must sit under the required heading."""
        for rel in ["docs/TUNING.md"]:
            text = open(os.path.join(REPO, rel), encoding="utf-8").read()
            if "Predicted direction" in text or "predicted direction" in text:
                self.assertIn("HYPOTHESIS (unmeasured)", text,
                              "%s predicts a direction without a "
                              "'HYPOTHESIS (unmeasured)' block" % rel)


def build_suite():
    # Do not litter tests/ with __pycache__; the repo layout is enforced.
    sys.dont_write_bytecode = True
    sys.path.insert(0, HERE)
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for name in TEST_MODULES:
        suite.addTests(loader.loadTestsFromName(name))
    suite.addTests(loader.loadTestsFromTestCase(ShellSyntax))
    suite.addTests(loader.loadTestsFromTestCase(PythonSyntax))
    suite.addTests(loader.loadTestsFromTestCase(RepoLayout))
    suite.addTests(loader.loadTestsFromTestCase(DocHygiene))
    return suite


def main() -> int:
    verbosity = 2 if ("-v" in sys.argv or "--verbose" in sys.argv) else 1
    suite = build_suite()

    if "--list" in sys.argv:
        def walk(s):
            for item in s:
                if isinstance(item, unittest.TestSuite):
                    yield from walk(item)
                else:
                    yield item.id()
        for test_id in sorted(walk(suite)):
            print(test_id)
        return 0

    print("thorip offline validation harness")
    print("repo: %s" % REPO)
    print("NOTE: this harness cannot tell you whether the driver compiles,")
    print("      loads, renders correctly, or is faster. See docs/TUNING.md.")
    print("-" * 72)
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
