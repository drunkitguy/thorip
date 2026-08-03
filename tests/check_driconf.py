#!/usr/bin/env python3
"""Validate a Turnip driconf .conf file.

Two independent checks:

  1. The file is well-formed XML and structurally legal per src/util/driconf.dtd
     (which elements may nest, which attributes exist).
  2. Every <option name="..."> used is actually DECLARED in tu_drirc_gen.py.
     Mesa itself enforces this at build time via drirc_gen.drirc_validate(), so
     catching it here turns a confusing mid-build meson failure into a clear
     message before the compiler is even invoked.

Also WARNS (does not reject) on `executable` / `executable_regexp` in a turnip
device section. This was a hard rejection until REVIEW.md R1-3 showed the
justification was half inference:

  VERIFIED — tu_device.cc:tu_init_dri_options() populates
  driConfigFileParseParams with only driverName / applicationName /
  applicationVersion / engineName / engineVersion, and the struct
  (src/util/xmlconfig.h) has no execname member.

  NOT VERIFIED — the conclusion that executable matching is therefore dead.
  driParseConfigFiles() sets execName independently of those params:
      if (!execname) execname = os_get_option("MESA_DRICONF_EXECUTABLE_OVERRIDE");
      if (!execname) execname = util_get_process_name();
  and on Android util_get_process_name() reaches getprogname() via the
  DETECT_OS_ANDROID arm of u_process.c. Whether bionic's getprogname() yields
  the package name in a zygote-forked app is unverified in either direction, and
  Android's Process.setArgV0() exists precisely to rename app processes.

So the key may or may not work, and arm 0101 now probes it rather than assuming.
The warning still fires because of a real hazard: unlike applicationName and
engineName, execName is NOT normalised — xmlconfig.c assigns
`userData.execName = execname;` with no fallback, util_get_process_name() can
return NULL, and parseAppAttr() calls strcmp()/regexec() on it without a NULL
check. Upstream's own 00-turnip-defaults.conf uses neither attribute anywhere.

Usage:
  check_driconf.py --conf 00-turnip-defaults.conf [--declared tu_drirc_gen.py]
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
import xml.etree.ElementTree as ET

# From src/util/driconf.dtd at the pinned SHA.
LEGAL_ATTRS = {
    "driconf": set(),
    "device": {"driver", "device"},
    # driconf.dtd's ATTLIST for <application> at the pinned SHA lists:
    #   name executable executable_regexp sha1 application_name_match
    #   application_versions
    # "blake3" is NOT in that DTD (REVIEW.md R1-18). It is allowed here as a
    # deliberate forward-compatibility allowance because driconf_static.py at the
    # same SHA reads xml.attrib.get('blake3'), i.e. the code accepts it while the
    # DTD has not caught up. This checker is therefore laxer than driconf.dtd on
    # exactly this one attribute, on purpose.
    "application": {"name", "executable", "executable_regexp", "sha1",
                    "blake3", "application_name_match", "application_versions"},
    "engine": {"engine_name_match", "engine_versions"},
    "option": {"name", "value"},
    "shader": {"type", "hash"},
}
REQUIRED_ATTRS = {
    "application": {"name"},
    "engine": {"engine_name_match"},
    "option": {"name", "value"},
}
UNPROVEN_ON_ANDROID = ("executable", "executable_regexp")


def declared_options(path: str) -> set[str]:
    """Extract declared option names from a *_drirc_gen.py file."""
    text = io.open(path, encoding="utf-8").read()
    names = set(re.findall(r'\b[BIEFS]\(\s*"([A-Za-z0-9_]+)"', text))
    # Options injected by drirc_gen.add_common_vk_options() are listed in a
    # VALID_COMMON_VK_OPTIONS set rather than declared inline.
    for block in re.findall(r"VALID_COMMON_VK_OPTIONS\s*=\s*\{(.*?)\}", text, re.S):
        names |= set(re.findall(r'"([A-Za-z0-9_]+)"', block))
    # WSI options come from add_common_vk_wsi_options(); they live in the shared
    # drirc_gen module, so look there too when it sits alongside.
    shared = os.path.join(os.path.dirname(path), "..", "..", "util", "drirc_gen.py")
    if os.path.isfile(shared):
        stext = io.open(shared, encoding="utf-8").read()
        names |= set(re.findall(r'\b[BIEFS]\(\s*"([A-Za-z0-9_]+)"', stext))
    return names


def check(conf_path: str, declared_path: str | None) -> tuple[list[str], list[str]]:
    """Return (problems, warnings). Problems fail; warnings are advisory."""
    problems: list[str] = []
    warnings: list[str] = []

    try:
        tree = ET.parse(conf_path)
    except ET.ParseError as exc:
        return ["%s is not well-formed XML: %s" % (conf_path, exc)], warnings
    root = tree.getroot()

    if root.tag != "driconf":
        problems.append("root element is <%s>, expected <driconf>" % root.tag)

    for elem in root.iter():
        legal = LEGAL_ATTRS.get(elem.tag)
        if legal is None:
            problems.append("unknown element <%s>" % elem.tag)
            continue
        for attr in elem.attrib:
            if attr not in legal:
                problems.append("<%s> has attribute %r which driconf.dtd does "
                                "not define (legal: %s)"
                                % (elem.tag, attr, ", ".join(sorted(legal)) or "none"))
        for attr in REQUIRED_ATTRS.get(elem.tag, set()):
            if attr not in elem.attrib:
                problems.append("<%s> is missing required attribute %r"
                                % (elem.tag, attr))

    for device in root.iter("device"):
        if device.get("driver") not in (None, "turnip"):
            continue
        for app in device.iter("application"):
            for attr in UNPROVEN_ON_ANDROID:
                if attr in app.attrib:
                    warnings.append(
                        "<application name=%r> uses %r. Whether this matches "
                        "under Turnip on Android is UNVERIFIED (bionic "
                        "getprogname() in a zygote-forked app), and execName is "
                        "not NULL-normalised the way applicationName/engineName "
                        "are, so parseAppAttr() could fault if it is NULL. "
                        "Upstream uses neither attribute. Acceptable in the 0101 "
                        "diagnostic probe, which exists to settle the question; "
                        "do not rely on it in a measurement arm."
                        % (app.get("name"), attr))

    # An <application>/<engine> with no <option> child is legal-ish XML but
    # pointless, and driconf.dtd requires at least one child.
    for tag in ("application", "engine"):
        for elem in root.iter(tag):
            if not list(elem):
                problems.append("<%s> %r has no <option> children; driconf.dtd "
                                "requires at least one"
                                % (tag, elem.get("name") or elem.get("engine_name_match")))

    used = {o.get("name") for o in root.iter("option") if o.get("name")}
    if declared_path:
        if not os.path.isfile(declared_path):
            problems.append("--declared file not found: %s" % declared_path)
        else:
            known = declared_options(declared_path)
            if not known:
                problems.append("parsed zero declared options out of %s; the "
                                "declaration format probably changed upstream"
                                % declared_path)
            else:
                for name in sorted(used - known):
                    problems.append(
                        "option %r is used but not declared in %s. Mesa's own "
                        "drirc_gen.drirc_validate() would abort the build here."
                        % (name, os.path.basename(declared_path)))

    return problems, warnings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conf", required=True)
    ap.add_argument("--declared", default=None,
                    help="path to tu_drirc_gen.py; option names are checked "
                         "against it when given")
    args = ap.parse_args(argv)

    if not os.path.isfile(args.conf):
        print("FAIL: no such file: %s" % args.conf, file=sys.stderr)
        return 2

    problems, warnings = check(args.conf, args.declared)
    for w in warnings:
        print("WARN: %s" % w, file=sys.stderr)
    if problems:
        for p in problems:
            print("FAIL: %s" % p, file=sys.stderr)
        return 1

    tree = ET.parse(args.conf)
    n_app = len(list(tree.iter("application")))
    n_eng = len(list(tree.iter("engine")))
    n_opt = len(list(tree.iter("option")))
    print("OK: %s - %d application, %d engine, %d option element(s)"
          % (os.path.basename(args.conf), n_app, n_eng, n_opt))
    return 0


if __name__ == "__main__":
    sys.exit(main())
