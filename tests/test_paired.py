#!/usr/bin/env python3
"""Paired-arm equivalence and generator-presence tests.

REVIEW.md R7-32 and R7-33.

Arm 0203 is arm 0201 with one compiled-in default flipped from false to true. That
equality is the entire justification for 0203: it is what makes the A1-versus-B
comparison in the measurement protocol a test of the sync implementation rather
than of an unknown mixture of changes. Nothing enforced it.

Upstream MR !39751 is still under review, so the likeliest future edit is "the MR
was revised, regenerate 0201" - after which 0203 keeps the old 56 KB, A1-versus-B
silently measures the MR revision as well as the sync path, and the A0-versus-A1
control cannot catch it because both arms derive from 0201. Nothing would fail:
both patches apply, both blob gates pass, the suite stays green, because each patch
is internally consistent. Same class as R1-5, where the reference profile drifted
from the patches it claimed to mirror.

Two layers, deliberately:
  * scripts/regen-kgsl-arms.sh emits both arms from ONE code path, so divergence
    is impossible by construction.
  * these tests detect it anyway, because a generator cannot stop a hand-edit.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PATCHES = os.path.join(REPO, "patches")
CHECKER = os.path.join(HERE, "check_paired_arms.py")

# (patch-a prefix, patch-b prefix, token-a, token-b). Add future pairs here; the
# table costs nothing and the next pair is covered for free.
PAIRED_ARMS = [("0201", "0203", "false", "true")]


def resolve(test, prefix):
    hits = [f for f in os.listdir(PATCHES)
            if f.startswith(prefix + "-") and f.endswith(".patch")]
    test.assertEqual(len(hits), 1,
                     "expected exactly one patch numbered %s, got %s"
                     % (prefix, hits))
    return os.path.join(PATCHES, hits[0])


def run_checker(*args):
    proc = subprocess.run([sys.executable, CHECKER, *args],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


class PairedArms(unittest.TestCase):
    def test_checker_exists(self):
        self.assertTrue(os.path.isfile(CHECKER), "missing %s" % CHECKER)

    def test_paired_arms_differ_only_by_their_token(self):
        for a, b, ta, tb in PAIRED_ARMS:
            with self.subTest(pair="%s/%s" % (a, b)):
                rc, out = run_checker(resolve(self, a), resolve(self, b),
                                      "--token-a", ta, "--token-b", tb)
                self.assertEqual(
                    rc, 0,
                    "arms %s and %s have drifted apart. They must be identical "
                    "except the documented %r -> %r default, or the A1-vs-B "
                    "measurement stops being a test of the sync implementation "
                    "alone. Regenerate BOTH with "
                    "scripts/regen-kgsl-arms.sh:\n%s" % (a, b, ta, tb, out))

    def test_checker_detects_an_injected_code_line(self):
        """A checker nobody has watched fail is not a gate.

        Simulates the exact failure mode: one arm regenerated, the other stale, so
        the stale one carries an extra non-comment line.
        """
        a, b, ta, tb = PAIRED_ARMS[0]
        src_b = resolve(self, b)
        needle = 'if (debug_get_bool_option("THORIP_KGSL_TL", %s) &&' % tb
        body = io.open(src_b, encoding="utf-8", errors="replace").read()
        self.assertIn(needle, body, "anchor for the tamper test is missing")

        # The needle occurs TWICE: once quoted in the commit message and once in
        # the diff body. Tamper only the diff copy - the checker reads from
        # "diff --git" onward, so injecting into the prose proves nothing. (The
        # first version of this test did exactly that and passed vacuously; the
        # self-test caught it, which is the reason to write self-tests.)
        cut = body.index("diff --git")
        head, diff = body[:cut], body[cut:]
        self.assertIn(needle, diff, "anchor missing from the diff body")

        tmp = tempfile.mkdtemp()
        try:
            tampered = os.path.join(tmp, os.path.basename(src_b))
            io.open(tampered, "w", encoding="utf-8", newline="").write(
                head + diff.replace(needle,
                                    "int thorip_drifted = 1;\n+   " + needle, 1))
            rc, out = run_checker(resolve(self, a), tampered,
                                  "--token-a", ta, "--token-b", tb)
            self.assertNotEqual(
                rc, 0,
                "the paired-arm checker did NOT notice an injected extra code "
                "line, so it is not guarding the invariant:\n" + out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_checker_detects_a_swapped_default(self):
        """If both arms end up with the same default, the pair is meaningless."""
        a, b, ta, tb = PAIRED_ARMS[0]
        src_b = resolve(self, b)
        body = io.open(src_b, encoding="utf-8", errors="replace").read()
        tmp = tempfile.mkdtemp()
        try:
            tampered = os.path.join(tmp, os.path.basename(src_b))
            io.open(tampered, "w", encoding="utf-8", newline="").write(
                body.replace('"THORIP_KGSL_TL", %s)' % tb,
                             '"THORIP_KGSL_TL", %s)' % ta))
            rc, out = run_checker(resolve(self, a), tampered,
                                  "--token-a", ta, "--token-b", tb)
            self.assertNotEqual(
                rc, 0,
                "two arms compiling the SAME default must fail: the pair would "
                "measure nothing:\n" + out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_comment_differences_are_tolerated(self):
        """The variant comments legitimately differ; only code must match."""
        a, b, ta, tb = PAIRED_ARMS[0]
        src_b = resolve(self, b)
        body = io.open(src_b, encoding="utf-8", errors="replace").read()
        tmp = tempfile.mkdtemp()
        try:
            tampered = os.path.join(tmp, os.path.basename(src_b))
            marker = "+    * DO NOT PROMOTE THIS ARM"
            self.assertIn(marker, body)
            io.open(tampered, "w", encoding="utf-8", newline="").write(
                body.replace(marker, "+    * an added comment line\n" + marker, 1))
            rc, out = run_checker(resolve(self, a), tampered,
                                  "--token-a", ta, "--token-b", tb)
            self.assertEqual(
                rc, 0,
                "an extra COMMENT line must not fail the pair check - the two "
                "arms carry deliberately different explanatory comments:\n" + out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class GeneratorIsCommitted(unittest.TestCase):
    """R7-33: an instruction to regenerate must name a tool that exists."""

    GENERATORS = [
        ("scripts/regen-kgsl-arms.sh", ["0201", "0203", "insert_kgsl_gate.py"]),
        ("scripts/regen-eden-profile.sh", ["series.arms", "thorip-eden.conf"]),
    ]

    def test_generators_are_committed(self):
        for rel, _ in self.GENERATORS:
            with self.subTest(generator=rel):
                self.assertTrue(
                    os.path.isfile(os.path.join(REPO, rel)),
                    "%s must be committed. The repo tells readers to regenerate "
                    "rather than hand-edit, and that instruction has to be "
                    "followable by someone who was not in the session that "
                    "wrote it (REVIEW.md R7-33)." % rel)

    def test_generators_reference_what_they_emit(self):
        for rel, needles in self.GENERATORS:
            path = os.path.join(REPO, rel)
            if not os.path.isfile(path):
                continue
            text = io.open(path, encoding="utf-8").read()
            for needle in needles:
                with self.subTest(generator=rel, needle=needle):
                    self.assertIn(needle, text,
                                  "%s does not reference %r" % (rel, needle))

    def test_message_templates_exist_for_the_paired_arms(self):
        tpl = os.path.join(REPO, "scripts", "templates")
        self.assertTrue(os.path.isdir(tpl), "missing scripts/templates/")
        for a, b, _, _ in PAIRED_ARMS:
            for prefix in (a, b):
                hits = [f for f in os.listdir(tpl) if f.startswith(prefix + "-")]
                with self.subTest(arm=prefix):
                    self.assertEqual(
                        len(hits), 1,
                        "expected one commit-message template for arm %s in "
                        "scripts/templates/, got %s" % (prefix, hits))

    def test_no_doc_claims_an_uncommitted_generator(self):
        """Guard the R7-33 defect itself: 'regenerate it' must be actionable."""
        conf = os.path.join(REPO, "config", "thorip-eden.conf")
        text = io.open(conf, encoding="utf-8").read()
        if "regenerate" in text.lower():
            self.assertIn(
                "regen-eden-profile.sh", text,
                "config/thorip-eden.conf tells the reader to regenerate but does "
                "not name the committed script that does it. That was R7-33: an "
                "instruction naming a tool that existed only in one session.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
