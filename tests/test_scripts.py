#!/usr/bin/env python3
"""Offline tests for the shell scripts a device owner actually runs.

package.sh, validate-package.sh and ab-test.sh had no automated coverage at all
(REVIEW.md R1-14) even though every one of them is testable without a toolchain,
a device or a compiler. These exercise them against the synthetic-ELF fixture
from test_artifacts.

Also covers:
  * R1-4  — build.sh must abort when patches/series is missing
  * R1-5  — config/thorip-eden.conf must be the exact union of the arm patches
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPTS = os.path.join(REPO, "scripts")
PATCHES = os.path.join(REPO, "patches")
CONFIG = os.path.join(REPO, "config")

HAVE_BASH = shutil.which("bash") is not None


def sh(script, *args, cwd=REPO, env=None):
    e = dict(os.environ)
    e.setdefault("NO_COLOR", "1")
    if env:
        e.update(env)
    proc = subprocess.run(["bash", os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, cwd=cwd, env=e)
    return proc.returncode, proc.stdout + proc.stderr


def staged_package(tmp, *, soname="libvulkan_freedreno.so", min_api=33,
                   library_name="libvulkan_freedreno.so", vendor="Mesa",
                   name="thorip-test", extra_file=None):
    """Build a staging dir that validate-package.sh can be pointed at."""
    import test_artifacts  # reuse the synthetic ELF builder
    lib = os.path.join(tmp, "libvulkan_freedreno.so")
    with io.open(lib, "wb") as fh:
        fh.write(test_artifacts.build_elf(soname=soname))
    meta = {
        "schemaVersion": 1, "name": name,
        "description": "thorip synthetic test package",
        "author": "thorip project", "packageVersion": "test-0",
        "vendor": vendor, "driverVersion": "26.2.0-rc3",
        "minApi": min_api, "libraryName": library_name,
    }
    io.open(os.path.join(tmp, "meta.json"), "w", encoding="utf-8").write(
        json.dumps(meta, indent=2) + "\n")
    if extra_file:
        io.open(os.path.join(tmp, extra_file), "w", encoding="utf-8").write("x")
    return tmp


@unittest.skipUnless(HAVE_BASH, "bash not available on this host")
class ValidatePackage(unittest.TestCase):
    def test_accepts_a_good_staged_package(self):
        tmp = tempfile.mkdtemp()
        staged_package(tmp)
        rc, out = sh("validate-package.sh", "--dir=" + tmp)
        self.assertEqual(rc, 0, "a correct staged package must pass:\n" + out)

    def test_rejects_library_name_mismatch(self):
        """STATUS W5: meta.json libraryName must equal the real soname."""
        tmp = tempfile.mkdtemp()
        staged_package(tmp, library_name="libvulkan_thorip.so")
        rc, out = sh("validate-package.sh", "--dir=" + tmp)
        self.assertNotEqual(rc, 0)
        self.assertIn("libraryName", out)

    def test_rejects_soname_mismatch(self):
        tmp = tempfile.mkdtemp()
        staged_package(tmp, soname="libvulkan_thorip.so")
        rc, out = sh("validate-package.sh", "--dir=" + tmp)
        self.assertNotEqual(rc, 0)
        self.assertIn("SONAME", out.upper())

    def test_rejects_min_api_mismatch(self):
        tmp = tempfile.mkdtemp()
        staged_package(tmp, min_api=30)
        rc, out = sh("validate-package.sh", "--dir=" + tmp)
        self.assertNotEqual(rc, 0)
        self.assertIn("minApi", out)

    def test_rejects_wrong_vendor(self):
        tmp = tempfile.mkdtemp()
        staged_package(tmp, vendor="thorip")
        rc, out = sh("validate-package.sh", "--dir=" + tmp)
        self.assertNotEqual(rc, 0)
        self.assertIn("vendor", out)

    def test_rejects_package_with_no_thorip_identity(self):
        """A package a user cannot tell apart from any other Turnip build."""
        tmp = tempfile.mkdtemp()
        staged_package(tmp, name="turnip")
        meta_path = os.path.join(tmp, "meta.json")
        meta = json.loads(io.open(meta_path, encoding="utf-8").read())
        meta["description"] = "a plain Turnip build"
        meta["author"] = "somebody else"
        io.open(meta_path, "w", encoding="utf-8").write(json.dumps(meta, indent=2))
        rc, out = sh("validate-package.sh", "--dir=" + tmp)
        self.assertNotEqual(rc, 0)
        self.assertIn("thorip", out)

    def test_stray_file_in_staging_dir_is_a_failure(self):
        """Was only a warning; a stray file means the dir is not what we think."""
        tmp = tempfile.mkdtemp()
        staged_package(tmp, extra_file="leftover.so")
        rc, out = sh("validate-package.sh", "--dir=" + tmp)
        self.assertNotEqual(rc, 0, "a stray staged file must fail:\n" + out)
        self.assertIn("unexpected file", out)

    def test_requires_one_of_dir_or_zip(self):
        rc, out = sh("validate-package.sh")
        self.assertNotEqual(rc, 0)
        rc, out = sh("validate-package.sh", "--dir=/x", "--zip=/y")
        self.assertNotEqual(rc, 0)
        self.assertIn("mutually exclusive", out)

    def test_zip_path_enforces_exact_member_set(self):
        """R1-13: the --zip= entry point accepted extra root-level members."""
        import zipfile
        tmp = tempfile.mkdtemp()
        staged_package(tmp)
        zpath = os.path.join(tmp, "extra.adpkg.zip")
        with zipfile.ZipFile(zpath, "w") as z:
            z.write(os.path.join(tmp, "libvulkan_freedreno.so"),
                    "libvulkan_freedreno.so")
            z.write(os.path.join(tmp, "meta.json"), "meta.json")
            z.writestr("README.txt", "should not be here")
        rc, out = sh("validate-package.sh", "--zip=" + zpath)
        self.assertNotEqual(rc, 0, "an extra zip member must be rejected:\n" + out)
        self.assertIn("expected exactly", out)

    def test_zip_path_accepts_exactly_two_members(self):
        import zipfile
        tmp = tempfile.mkdtemp()
        staged_package(tmp)
        zpath = os.path.join(tmp, "good.adpkg.zip")
        with zipfile.ZipFile(zpath, "w") as z:
            z.write(os.path.join(tmp, "libvulkan_freedreno.so"),
                    "libvulkan_freedreno.so")
            z.write(os.path.join(tmp, "meta.json"), "meta.json")
        rc, out = sh("validate-package.sh", "--zip=" + zpath)
        self.assertEqual(rc, 0, "a well-formed zip must pass:\n" + out)

    def test_zip_path_rejects_nested_member(self):
        import zipfile
        tmp = tempfile.mkdtemp()
        staged_package(tmp)
        zpath = os.path.join(tmp, "nested.adpkg.zip")
        with zipfile.ZipFile(zpath, "w") as z:
            z.write(os.path.join(tmp, "libvulkan_freedreno.so"),
                    "sub/libvulkan_freedreno.so")
            z.write(os.path.join(tmp, "meta.json"), "meta.json")
        rc, out = sh("validate-package.sh", "--zip=" + zpath)
        self.assertNotEqual(rc, 0)
        self.assertIn("root-level", out)


@unittest.skipUnless(HAVE_BASH, "bash not available on this host")
class AbTest(unittest.TestCase):
    def test_requires_an_arm(self):
        rc, out = sh("ab-test.sh")
        self.assertNotEqual(rc, 0)
        self.assertIn("--arm=", out)

    def test_rejects_unknown_arm(self):
        rc, out = sh("ab-test.sh", "--arm=9999", "--no-build")
        self.assertNotEqual(rc, 0)
        self.assertIn("no patch numbered 9999", out)

    def test_writes_template_outside_the_build_tree(self):
        """R1-21: results must not live where build.sh does rm -rf."""
        rc, out = sh("ab-test.sh", "--arm=0104", "--no-build")
        self.assertEqual(rc, 0, out)
        expected = os.path.join(REPO, "docs", "results", "RESULTS-0104.md")
        self.assertTrue(os.path.isfile(expected),
                        "expected the template at docs/results/, got:\n" + out)
        body = io.open(expected, encoding="utf-8").read()
        self.assertIn("p99.9 frametime", body)
        self.assertIn("LAST minute", body)
        self.assertNotIn("/out/", out.replace("\\", "/"))

    def test_lrz_arms_get_the_mandatory_visual_gate(self):
        for arm in ("0105", "0106"):
            with self.subTest(arm=arm):
                rc, out = sh("ab-test.sh", "--arm=" + arm, "--no-build")
                self.assertEqual(rc, 0, out)
                body = io.open(os.path.join(REPO, "docs", "results",
                                            "RESULTS-%s.md" % arm),
                               encoding="utf-8").read()
                self.assertIn("MANDATORY", body)
                self.assertIn("the Depths", body)

    def test_probe_arms_declare_their_data_inadmissible(self):
        for arm in ("0101", "0107"):
            with self.subTest(arm=arm):
                rc, out = sh("ab-test.sh", "--arm=" + arm, "--no-build")
                self.assertEqual(rc, 0, out)
                body = io.open(os.path.join(REPO, "docs", "results",
                                            "RESULTS-%s.md" % arm),
                               encoding="utf-8").read()
                self.assertIn("ADMISSIBLE", body.upper())
                self.assertIn("thorip-probe-CONTROL", body)

    def test_exec_probe_template_is_gated_on_0101(self):
        """R2-28: 0107 must tell the tester not to run it unconditionally."""
        rc, out = sh("ab-test.sh", "--arm=0107", "--no-build")
        self.assertEqual(rc, 0, out)
        body = io.open(os.path.join(REPO, "docs", "results", "RESULTS-0107.md"),
                       encoding="utf-8").read()
        self.assertIn("PREREQUISITE", body)
        self.assertIn("CONTROL-only", body)
        self.assertIn("thorip-probe-EXECEXACT", body)
        # The crash outcome must be presented as a result, not as a bug.
        self.assertIn("THIS IS THE RESULT", body.upper())

    def test_0101_template_does_not_mention_exec_probes(self):
        """The gating probe's instructions must not describe another arm's keys."""
        rc, out = sh("ab-test.sh", "--arm=0101", "--no-build")
        self.assertEqual(rc, 0, out)
        body = io.open(os.path.join(REPO, "docs", "results", "RESULTS-0101.md"),
                       encoding="utf-8").read()
        self.assertNotIn("EXECEXACT", body)
        self.assertNotIn("EXECREGEX", body)


@unittest.skipUnless(HAVE_BASH, "bash not available on this host")
class BuildGuards(unittest.TestCase):
    def test_aborts_when_series_is_missing(self):
        """R1-4: the guard used to print an error and carry on."""
        series = os.path.join(PATCHES, "series")
        backup = series + ".testbak"
        shutil.move(series, backup)
        try:
            rc, out = sh("build.sh", "--verify-patches")
            self.assertNotEqual(
                rc, 0,
                "build.sh must ABORT when patches/series is missing, not "
                "continue with an empty patch list and ship an upstream build "
                "labelled 'default':\n" + out)
            self.assertIn("series", out)
        finally:
            shutil.move(backup, series)

    def test_rejects_exclude_in_baseline_mode(self):
        rc, out = sh("build.sh", "--baseline", "--exclude=0101")
        self.assertNotEqual(rc, 0)
        self.assertIn("no effect", out)

    def test_rejects_empty_out(self):
        rc, out = sh("build.sh", "--out=")
        self.assertNotEqual(rc, 0)
        self.assertIn("empty value", out)

    def test_rejects_out_root(self):
        rc, out = sh("build.sh", "--out=/")
        self.assertNotEqual(rc, 0)
        self.assertIn("filesystem root", out)

    def test_rejects_incremental_baseline(self):
        rc, out = sh("build.sh", "--baseline", "--incremental")
        self.assertNotEqual(rc, 0)
        self.assertIn("incremental", out.lower())

    def test_help_does_not_print_shell_source(self):
        """R1-17: the usage range used to run past the comment block."""
        rc, out = sh("build.sh", "--help")
        self.assertEqual(rc, 0, out)
        for leak in ("set -euo pipefail", "shellcheck source=", "BASH_SOURCE"):
            self.assertNotIn(leak, out,
                             "--help leaked shell source (%r)" % leak)
        self.assertIn("--baseline", out)


class ProfileFidelity(unittest.TestCase):
    """R1-5: config/thorip-eden.conf must mirror the arm patches exactly."""

    @staticmethod
    def added_xml(patch_path):
        return "".join(
            line[1:] for line in io.open(patch_path, encoding="utf-8")
            if line.startswith("+") and not line.startswith("+++"))

    ANCHOR = "src/freedreno/vulkan/00-turnip-defaults.conf"

    def arm_files(self):
        """Only the DRICONF arms. The 02xx source-code arms change C/C++, not
        driconf data, so they have nothing to mirror into the reference profile
        and must not be summed into its expected element counts."""
        arms = []
        for raw in io.open(os.path.join(PATCHES, "series.arms"), encoding="utf-8"):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            fname = line.split()[-1]
            body = io.open(os.path.join(PATCHES, fname), encoding="utf-8",
                           errors="replace").read()
            if ("+++ b/" + self.ANCHOR) in body:
                arms.append(fname)
        return arms

    def test_element_counts_match_the_union_of_arms(self):
        want_app = want_eng = want_opt = 0
        for a in self.arm_files():
            added = self.added_xml(os.path.join(PATCHES, a))
            want_app += added.count("<application ")
            want_eng += added.count("<engine ")
            want_opt += added.count("<option ")

        tree = ET.parse(os.path.join(CONFIG, "thorip-eden.conf"))
        got_app = len(list(tree.iter("application")))
        got_eng = len(list(tree.iter("engine")))
        got_opt = len(list(tree.iter("option")))

        self.assertEqual(
            (got_app, got_eng, got_opt), (want_app, want_eng, want_opt),
            "config/thorip-eden.conf has (app=%d engine=%d option=%d) but the "
            "arm patches add (app=%d engine=%d option=%d). The reference profile "
            "has drifted from the patches it claims to mirror - the <engine> "
            "half is the half that fires if Eden sets pEngineName but not a "
            "matching pApplicationName, so omitting it misleads a reader about "
            "what a build does (REVIEW.md R1-5). Regenerate the profile body "
            "from patches/series.arms."
            % (got_app, got_eng, got_opt, want_app, want_eng, want_opt))

    def test_every_arm_option_pair_appears_in_the_profile(self):
        profile = io.open(os.path.join(CONFIG, "thorip-eden.conf"),
                          encoding="utf-8").read()
        for a in self.arm_files():
            added = self.added_xml(os.path.join(PATCHES, a))
            for name, value in re.findall(
                    r'<option name="([^"]+)" value="([^"]+)"', added):
                with self.subTest(arm=a, option=name):
                    self.assertIn(
                        '<option name="%s" value="%s"' % (name, value), profile,
                        "arm %s sets %s=%s but config/thorip-eden.conf does not "
                        "show it" % (a, name, value))

    def test_profile_carries_engine_blocks_for_every_measurement_arm(self):
        """The specific omission R1-5 found: engine halves were all missing."""
        profile = io.open(os.path.join(CONFIG, "thorip-eden.conf"),
                          encoding="utf-8").read()
        n_engine = profile.count("<engine ")
        self.assertGreaterEqual(
            n_engine, 6,
            "expected at least one <engine> block per measurement arm plus the "
            "probe's two; found %d" % n_engine)


if __name__ == "__main__":
    unittest.main(verbosity=2)
