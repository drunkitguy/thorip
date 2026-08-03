#!/usr/bin/env python3
"""Insert thorip's default-off/default-on gate at upstream MR !39751's probe site.

Used by scripts/regen-kgsl-arms.sh for BOTH arm 0201 (default false) and arm 0203
(default true). Keeping the insertion in one place is what makes the two arms
structurally identical apart from the default token and the variant comment
(REVIEW.md R7-32) - there is no second copy of this logic to drift from.

The gate replaces the MR's own unconditional probe:

    if (kgsl_timeline_create_ioctl(fd, 0, &dummy_timeline_id) == 0) {

Short-circuit order is deliberate. With the option off the probe ioctl is not
issued at all, so a disabled build makes no extra kernel calls.

Verified against the pinned tree rather than assumed: util/u_debug.h is already
included by tu_knl_kgsl.cc (line 22) so debug_get_bool_option needs no new
include, the same idiom appears at tu_knl.cc:412 and tu_knl_drm_virtio.cc:1231,
and dummy_timeline_id is declared by the MR's own earlier hunk.
"""

from __future__ import annotations

import argparse
import io
import sys

PROBE = """   /* Prefer timeline-based sync implementation if supported by the kernel. */
   if (kgsl_timeline_create_ioctl(fd, 0, &dummy_timeline_id) == 0) {
"""

# Per-variant comment. This is the ONLY prose that differs between the two arms;
# everything else about the inserted code is shared.
COMMENT_OFF = """   /* thorip: the timeline sync implementation is OPT-IN, not preferred.
    *
    * Upstream MR !39751 prefers timelines whenever the kernel probe succeeds.
    * thorip gates that on THORIP_KGSL_TL because a synchronisation change on an
    * unverified kernel presents as hangs, GPU resets or intermittent corruption
    * rather than as a clean failure, and nobody on this project has run this code
    * on an AYN Thor Pro. Default false keeps the SYNCOBJ path that shipped
    * builds already use.
    *
    * NOTE: this gates SELECTION only. It does not revert the patch - the MR also
    * restructures the submit and bind paths unconditionally. See the patch header
    * for the full enumeration of what is NOT covered.
    *
    * Read through debug_get_bool_option() so it resolves as an environment
    * variable AND as an Android property, since getenv() is unreliable in a
    * zygote-forked app. The mapped property is debug.mesa.thorip.kgsl.tl
    * (25 characters, inside bionic's PROP_NAME_MAX of 32).
    *
    * Short-circuit order matters: when the option is off the probe ioctl is not
    * issued at all, so a disabled build makes no extra kernel calls.
    */
"""

COMMENT_ON = """   /* thorip: timeline sync ENABLED BY DEFAULT in this build.
    *
    * This is the paired-build "on" variant of arm 0201 (PLAN section 6.4(c)).
    * 0201 compiles the same gate with a default of false; this one defaults to
    * true. Shipping the two as separate .adpkg.zip files removes "did the option
    * reach the process?" from the measurement entirely, which matters because on
    * Android an environment variable often does not reach a zygote-forked app and
    * a property lookup cannot be confirmed from inside the driver
    * (REVIEW.md R6-31).
    *
    * Both arms are emitted by scripts/regen-kgsl-arms.sh from one code path, so
    * they cannot drift apart; tests/test_series.py::PairedArms asserts it too.
    *
    * The option is still read, so it remains a kill-switch: THORIP_KGSL_TL=0, or
    * the property debug.mesa.thorip.kgsl.tl set to 0, forces SYNCOBJ. Setting it
    * to the empty string does NOT, because os_get_android_option() only returns a
    * value when __system_property_get() reports len > 0.
    *
    * DO NOT PROMOTE THIS ARM TOWARD patches/series. Default-on is correct for a
    * paired measurement build and wrong for a shipped build: nothing about this
    * code path has been compiled, let alone run, and STATUS W6 requires a default
    * of upstream behaviour until a device owner has measured it.
    */
"""

GATE = """   if (debug_get_bool_option("THORIP_KGSL_TL", %s) &&
       kgsl_timeline_create_ioctl(fd, 0, &dummy_timeline_id) == 0) {
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", required=True, help="path to tu_knl_kgsl.cc (MR applied)")
    ap.add_argument("--default", required=True, choices=["false", "true"])
    args = ap.parse_args(argv)

    try:
        text = io.open(args.file, "r", encoding="utf-8", newline="").read()
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    n = text.count(PROBE)
    if n != 1:
        print("error: expected exactly one MR probe site in %s, found %d.\n"
              "The MR was revised or already patched; refusing to guess."
              % (args.file, n), file=sys.stderr)
        return 1

    comment = COMMENT_OFF if args.default == "false" else COMMENT_ON
    replacement = comment + (GATE % args.default)
    io.open(args.file, "w", encoding="utf-8", newline="").write(
        text.replace(PROBE, replacement))
    print("  gate inserted (default=%s)" % args.default)
    return 0


if __name__ == "__main__":
    sys.exit(main())
