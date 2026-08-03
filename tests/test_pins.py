#!/usr/bin/env python3
"""Consistency of the pins: BASELINE.env vs Dockerfile vs config templates.

Two files can each be internally valid and still disagree, which would silently
produce two different toolchains. These tests make that a test failure.
"""

from __future__ import annotations

import io
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(REPO, "config")
SCRIPTS = os.path.join(REPO, "scripts")


def load_env(path):
    """Parse a trivial KEY="value" shell env file."""
    out = {}
    with io.open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)="?(.*?)"?$', line)
            if m:
                out[m.group(1)] = m.group(2)
    return out


class Baseline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = load_env(os.path.join(CONFIG, "BASELINE.env"))

    def test_required_pins_present_and_non_empty(self):
        required = [
            "MESA_REMOTE", "MESA_MIRROR", "MESA_FETCH_FROM", "MESA_COMMIT",
            "MESA_VERSION", "MESA_BRANCH", "MESA_PINNED_DATE",
            "MESA_ANCHOR_PATH", "MESA_ANCHOR_BLOB",
            "NDK_VERSION", "NDK_ZIP_URL", "PLATFORM_SDK_VERSION",
            "CLANG_TRIPLE", "ANDROID_ABI", "MESON_VERSION", "NINJA_VERSION",
            "DOCKER_BASE_IMAGE", "DOCKER_BASE_DIGEST",
            "THORIP_NAME", "THORIP_LIBRARY_NAME", "THORIP_VENDOR",
            "THORIP_MIN_API", "THORIP_META_SCHEMA_VERSION",
        ]
        for key in required:
            with self.subTest(key=key):
                self.assertIn(key, self.env, "BASELINE.env is missing %s" % key)
                self.assertNotEqual(self.env[key], "",
                                    "BASELINE.env %s is empty; the build must "
                                    "never fall back to 'latest'" % key)

    def test_mesa_commit_is_a_full_sha(self):
        sha = self.env["MESA_COMMIT"]
        self.assertRegex(sha, r"^[0-9a-f]{40}$",
                         "MESA_COMMIT must be a full 40-char lowercase SHA")

    def test_anchor_blob_is_a_sha(self):
        self.assertRegex(self.env["MESA_ANCHOR_BLOB"], r"^[0-9a-f]{40}$")

    def test_soname_is_never_forked(self):
        """STATUS W5: AdrenoTools resolves the driver by this exact name."""
        self.assertEqual(self.env["THORIP_LIBRARY_NAME"],
                         "libvulkan_freedreno.so",
                         "the soname must stay libvulkan_freedreno.so; fork "
                         "identity belongs in meta.json only")
        self.assertEqual(self.env["THORIP_VENDOR"], "Mesa")

    def test_min_api_matches_compiled_sdk(self):
        self.assertEqual(self.env["THORIP_MIN_API"],
                         self.env["PLATFORM_SDK_VERSION"],
                         "meta.json minApi must equal the API level the .so is "
                         "compiled against")
        api = int(self.env["THORIP_MIN_API"])
        self.assertGreaterEqual(api, 28, "PLAN sec.5.8 sets 28 as the floor")
        self.assertLessEqual(api, 33, "the verified device is Android 13 = API 33")

    def test_clang_triple_agrees_with_sdk_and_abi(self):
        self.assertEqual(self.env["ANDROID_ABI"], "arm64-v8a")
        self.assertEqual(
            self.env["CLANG_TRIPLE"],
            "aarch64-linux-android%s" % self.env["PLATFORM_SDK_VERSION"],
            "CLANG_TRIPLE must encode the same API level as "
            "PLATFORM_SDK_VERSION, or the .so targets a different API than "
            "meta.json advertises")

    def test_docker_digest_is_pinned(self):
        self.assertRegex(self.env["DOCKER_BASE_DIGEST"], r"^sha256:[0-9a-f]{64}$",
                         "the container base image must be pinned by digest, "
                         "not left to a floating tag")

    def test_meson_pin_satisfies_mesa_requirement(self):
        parts = [int(re.sub(r"\D", "", p) or 0)
                 for p in self.env["MESON_VERSION"].split(".")]
        while len(parts) < 3:
            parts.append(0)
        self.assertGreaterEqual(tuple(parts), (1, 4, 0),
                                "Mesa 26.2 declares meson_version >= 1.4.0")

    def test_ndk_url_matches_ndk_version(self):
        self.assertIn(self.env["NDK_VERSION"], self.env["NDK_ZIP_URL"],
                      "NDK_ZIP_URL must point at the pinned NDK_VERSION")


class DockerfilePins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = load_env(os.path.join(CONFIG, "BASELINE.env"))
        cls.dockerfile = io.open(os.path.join(SCRIPTS, "Dockerfile"),
                                 encoding="utf-8").read()

    def test_base_image_digest_matches_baseline(self):
        m = re.search(r"^FROM\s+(\S+)", self.dockerfile, re.M)
        self.assertIsNotNone(m, "Dockerfile has no FROM line")
        from_line = m.group(1)
        self.assertIn("@sha256:", from_line,
                      "the Dockerfile FROM must be digest-pinned")
        self.assertIn(self.env["DOCKER_BASE_DIGEST"], from_line,
                      "Dockerfile base digest disagrees with "
                      "BASELINE.env DOCKER_BASE_DIGEST")
        self.assertTrue(from_line.startswith(self.env["DOCKER_BASE_IMAGE"]),
                        "Dockerfile base image name disagrees with "
                        "BASELINE.env DOCKER_BASE_IMAGE")

    def test_tool_versions_match_baseline(self):
        for env_key, arg_name in (("MESON_VERSION", "MESON_VERSION"),
                                  ("NINJA_VERSION", "NINJA_VERSION"),
                                  ("MAKO_VERSION", "MAKO_VERSION")):
            if env_key not in self.env:
                continue
            with self.subTest(tool=arg_name):
                m = re.search(r"^ARG\s+%s=(\S+)" % arg_name, self.dockerfile, re.M)
                self.assertIsNotNone(m, "Dockerfile has no ARG %s" % arg_name)
                self.assertEqual(
                    m.group(1), self.env[env_key],
                    "Dockerfile ARG %s=%s disagrees with BASELINE.env %s=%s; the "
                    "container and a bare WSL build would use different tools"
                    % (arg_name, m.group(1), env_key, self.env[env_key]))


class CrossFileTemplate(unittest.TestCase):
    def test_placeholders_are_all_substituted_by_build(self):
        """Every @TOKEN@ in the cross template must be one build.sh replaces."""
        tmpl = io.open(os.path.join(CONFIG, "android-aarch64-cross.meson.in"),
                       encoding="utf-8").read()
        build = io.open(os.path.join(SCRIPTS, "build.sh"), encoding="utf-8").read()
        for token in sorted(set(re.findall(r"@[A-Z_]+@", tmpl))):
            with self.subTest(token=token):
                self.assertIn(token, build,
                              "cross template uses %s but scripts/build.sh never "
                              "substitutes it, so the generated cross file would "
                              "be invalid" % token)

    def test_targets_aarch64_android(self):
        tmpl = io.open(os.path.join(CONFIG, "android-aarch64-cross.meson.in"),
                       encoding="utf-8").read()
        self.assertIn("system       = 'android'", tmpl)
        self.assertIn("cpu_family   = 'aarch64'", tmpl)
        self.assertNotIn("ccache", tmpl,
                         "ccache is not a declared prerequisite; keep the cross "
                         "file dependency-free")


class MetaTemplate(unittest.TestCase):
    def test_template_covers_the_adpkg_schema(self):
        tmpl = io.open(os.path.join(CONFIG, "meta.json.in"),
                       encoding="utf-8").read()
        for key in ("schemaVersion", "name", "author", "packageVersion",
                    "vendor", "driverVersion", "minApi", "libraryName",
                    "description"):
            with self.subTest(key=key):
                self.assertIn('"%s"' % key, tmpl,
                              "meta.json.in is missing the %r field" % key)

    def test_numeric_fields_are_unquoted(self):
        tmpl = io.open(os.path.join(CONFIG, "meta.json.in"),
                       encoding="utf-8").read()
        for key, token in (("schemaVersion", "@SCHEMA_VERSION@"),
                           ("minApi", "@MIN_API@")):
            with self.subTest(key=key):
                self.assertRegex(
                    tmpl, r'"%s":\s*%s' % (key, re.escape(token)),
                    "%s must be an unquoted JSON number in the template" % key)


if __name__ == "__main__":
    unittest.main(verbosity=2)
