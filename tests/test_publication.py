#!/usr/bin/env python3
"""Publication-metadata tests: licence, attribution, and the honesty of the front page.

This module exists because the repository is published publicly. That changes the
threat model: the audience for an AdrenoTools-adjacent repo routinely downloads and
flashes driver zips, and nothing here has ever been compiled or measured. The README
is therefore a correctness surface, not decoration.

It also owns the canonical root-file sets, and run_tests.py imports them from here
rather than keeping its own copy. That is deliberate. A duplicated allowlist would
be two artifacts that must agree with only one checked - the shape behind R1-5,
R5-30 and R7-32 - so there is exactly one definition and it lives next to the tests
that enforce it.

  REQUIRED_ROOT_FILES  must exist and be non-empty.
  OPTIONAL_ROOT_FILES  permitted in the root, but not obligatory.

Both together are what PROJECT_BRIEF section 7 permits in the root after the human's
publication ruling (E5). The sets are CLOSED: adding a name to make a failing test
pass is the W11 violation - move the file to its owning directory instead.
"""

from __future__ import annotations

import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

# Files GitHub renders only from the repository root. Burying LICENSE or README in
# docs/ would mean publishing an unbuilt driver project with no visible warning and
# no licence, to the audience least likely to go looking for either.
REQUIRED_ROOT_FILES = ("README.md", "LICENSE", "ATTRIBUTION.md")

# Permitted but not required: absence breaks nothing and misleads no one.
OPTIONAL_ROOT_FILES = (".gitignore",)

ALLOWED_ROOT_FILES = frozenset(REQUIRED_ROOT_FILES) | frozenset(OPTIONAL_ROOT_FILES)


def _read(name: str) -> str:
    with open(os.path.join(REPO, name), encoding="utf-8") as handle:
        return handle.read()


class PublicationFiles(unittest.TestCase):
    def test_required_files_exist_and_are_non_empty(self):
        """Permitting a file is not the same as requiring it.

        Without this, the allowlist is pure permission: LICENSE or ATTRIBUTION.md
        could be deleted and the suite would stay green while the repository
        silently redistributed Mesa and upstream MR !39751 with neither licence
        nor credit.
        """
        for name in REQUIRED_ROOT_FILES:
            path = os.path.join(REPO, name)
            with self.subTest(file=name):
                self.assertTrue(
                    os.path.isfile(path),
                    "%s is missing from the repo root. This repository "
                    "redistributes Mesa (MIT) and upstream MR !39751; it may not "
                    "be published without a licence and attribution." % name)
                self.assertGreater(
                    os.path.getsize(path), 0,
                    "%s exists but is empty, which is worse than absent - it "
                    "looks like compliance without being it." % name)


class Attribution(unittest.TestCase):
    def test_names_the_redistributed_merge_request(self):
        self.assertIn(
            "39751", _read("ATTRIBUTION.md"),
            "ATTRIBUTION.md must name the merge request whose ~46 KB of C this "
            "project redistributes in arms 0201/0203.")

    def test_discloses_the_unresolved_author_gap(self):
        """The synthetic `From:` placeholder is only honest while the gap is stated.

        gitlab.freedesktop.org is Anubis-protected and returned Access Denied to
        every automated fetch including its REST API, so patches 0201/0203 carry
        `thorip <thorip@invalid.local>` rather than a guessed name. Drop the
        disclosure and that placeholder starts reading like a real authorship
        claim for someone else's work.
        """
        text = _read("ATTRIBUTION.md")
        self.assertRegex(
            text, r"(?i)unable to determine|author'?s name",
            "ATTRIBUTION.md must keep disclosing that MR !39751's author is "
            "unidentified, so the synthetic From: placeholder cannot be mistaken "
            "for a real authorship claim.")

    def test_does_not_claim_authorship_of_upstream_work(self):
        text = _read("ATTRIBUTION.md")
        self.assertRegex(
            text, r"(?i)not (this project'?s|thorip'?s|our) work",
            "ATTRIBUTION.md must state plainly that MR !39751 is not this "
            "project's work.")


class ReadmeHonesty(unittest.TestCase):
    """The README is the only thing most visitors will read. It must carry the
    same limitations the internal docs do, above the fold and in plain words.

    Each assertion here corresponds to a way a reader could be misled into
    installing an untested driver.
    """

    def setUp(self):
        self.text = _read("README.md")
        # "Above the fold": roughly what renders before a reader has to scroll.
        self.head = "\n".join(self.text.splitlines()[:60])

    def test_states_nothing_has_been_compiled(self):
        self.assertRegex(
            self.head, r"(?i)never been compiled|not been compiled|nothing .{0,40}compiled",
            "The README must state above the fold that nothing here has been "
            "compiled, loaded or run.")

    def test_states_no_performance_claim_is_proven(self):
        self.assertRegex(
            self.head, r"(?i)no performance claim|none proven|not.{0,30}proven|zero measurements",
            "The README must state that no performance claim is proven.")

    def test_states_the_default_build_equals_upstream(self):
        self.assertRegex(
            self.head, r"(?i)bit-identical|identical to upstream",
            "The README must state that a default build is bit-identical to "
            "upstream Mesa, so nobody expects a behavioural change by default.")

    def test_points_users_at_real_driver_distributions(self):
        """Someone who wants a working driver should leave with a working driver."""
        for project in ("purple-turnip", "AdrenoToolsDrivers"):
            with self.subTest(project=project):
                self.assertIn(
                    project, self.text,
                    "The README should redirect people who want an actual "
                    "maintained Turnip build to one, rather than leaving them "
                    "with this.")

    def test_warns_against_shipping_or_measuring_the_probe_arm(self):
        """Arm 0101 renames the GPU for every Vulkan app and yields no admissible
        performance data. Both halves of that must reach the reader."""
        self.assertRegex(
            self.text, r"(?i)never ship",
            "The README must warn that a 0101 probe build must not be shipped "
            "to anyone.")
        self.assertRegex(
            self.text, r"(?i)no performance numbers|produce no performance",
            "The README must warn that a 0101 build produces no admissible "
            "performance data - Eden may key workarounds on GPU name, which "
            "would confound any measurement taken from it.")

    def test_records_the_pinned_baseline(self):
        self.assertIn(
            "5db7111ffb9f932815baf7b299cd4db772e6d301", self.text,
            "The README must record the full pinned Mesa SHA so a reader can "
            "verify provenance without running anything.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
