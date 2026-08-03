#!/usr/bin/env python3
"""Render config/meta.json.in into a valid AdrenoTools meta.json.

Substitution is done on the template so the field set stays visible in one
place (config/meta.json.in) rather than being buried in shell quoting. The
result is parsed as JSON before it is written, so a bad substitution fails here
instead of at driver-load time on the device.

Usage:
  gen_meta.py --template config/meta.json.in --out out/x/meta.json \
              --schema-version 1 --name thorip --description "..." \
              --author "..." --package-version "..." --vendor Mesa \
              --driver-version 26.2.0-rc3 --min-api 33 \
              --library-name libvulkan_freedreno.so
"""

from __future__ import annotations

import argparse
import io
import json
import sys

# Keys AdrenoTools' ADPKG schema expects. "description" and "libraryName" are
# documented as optional but thorip always writes them: libraryName is what the
# validator cross-checks against the real DT_SONAME (STATUS W5), and description
# is where the patch-arm identity lives so builds are distinguishable in the UI.
REQUIRED_KEYS = {
    "schemaVersion", "name", "author", "packageVersion",
    "vendor", "driverVersion", "minApi",
}
OPTIONAL_KEYS = {"description", "libraryName"}
INT_KEYS = {"schemaVersion", "minApi"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--template", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--schema-version", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--description", required=True)
    ap.add_argument("--author", required=True)
    ap.add_argument("--package-version", required=True)
    ap.add_argument("--vendor", required=True)
    ap.add_argument("--driver-version", required=True)
    ap.add_argument("--min-api", required=True)
    ap.add_argument("--library-name", required=True)
    args = ap.parse_args(argv)

    subs = {
        "@SCHEMA_VERSION@": args.schema_version,
        "@NAME@": args.name,
        "@DESCRIPTION@": args.description,
        "@AUTHOR@": args.author,
        "@PACKAGE_VERSION@": args.package_version,
        "@VENDOR@": args.vendor,
        "@DRIVER_VERSION@": args.driver_version,
        "@MIN_API@": args.min_api,
        "@LIBRARY_NAME@": args.library_name,
    }

    try:
        text = io.open(args.template, encoding="utf-8").read()
    except OSError as exc:
        print("error: cannot read template: %s" % exc, file=sys.stderr)
        return 2

    for key, value in subs.items():
        if key not in text:
            print("error: template %s has no placeholder %s"
                  % (args.template, key), file=sys.stderr)
            return 2
        # Integer-valued fields are unquoted in the template, so they must not be
        # JSON-escaped; string fields must be.
        if key in ("@SCHEMA_VERSION@", "@MIN_API@"):
            if not value.isdigit():
                print("error: %s must be an integer, got %r" % (key, value),
                      file=sys.stderr)
                return 2
            rendered = value
        else:
            rendered = json.dumps(value)[1:-1]   # escape, drop outer quotes
        text = text.replace(key, rendered)

    if "@" in text and any("@" in ln for ln in text.splitlines() if ":" in ln):
        leftovers = [ln.strip() for ln in text.splitlines() if "@" in ln]
        if leftovers:
            print("error: unsubstituted placeholder(s) remain: %s"
                  % "; ".join(leftovers), file=sys.stderr)
            return 2

    try:
        obj = json.loads(text)
    except ValueError as exc:
        print("error: substitution produced invalid JSON: %s" % exc,
              file=sys.stderr)
        print(text, file=sys.stderr)
        return 1

    missing = REQUIRED_KEYS - set(obj)
    if missing:
        print("error: meta.json is missing required key(s): %s"
              % ", ".join(sorted(missing)), file=sys.stderr)
        return 1
    unknown = set(obj) - REQUIRED_KEYS - OPTIONAL_KEYS
    if unknown:
        print("error: meta.json has unrecognised key(s): %s"
              % ", ".join(sorted(unknown)), file=sys.stderr)
        return 1
    for key in INT_KEYS:
        if not isinstance(obj[key], int) or isinstance(obj[key], bool):
            print("error: meta.json %r must be a JSON number, got %r"
                  % (key, obj[key]), file=sys.stderr)
            return 1

    io.open(args.out, "w", encoding="utf-8", newline="\n").write(
        json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    print("wrote %s (%s)" % (args.out, ", ".join(sorted(obj))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
