#!/usr/bin/env bash
#
# thorip - AdrenoTools package validator.
#
#   scripts/validate-package.sh --dir=out/default        # staged dir
#   scripts/validate-package.sh --zip=out/x/thorip-*.zip # finished package
#
# Enforces STATUS W5. The build FAILS if any of these disagree:
#   * the .so filename on disk
#   * the ELF DT_SONAME inside it
#   * meta.json "libraryName"
# and additionally if the ELF is not aarch64, or minApi is inconsistent with the
# Android 13 baseline / the API the library was compiled against.
#
set -euo pipefail

# shellcheck source=lib/common.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

DIR=""; ZIP=""
for arg in "$@"; do
  case "$arg" in
    --dir=*) DIR="${arg#*=}" ;;
    --zip=*) ZIP="${arg#*=}" ;;
    -h|--help) sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $arg" ;;
  esac
done
[ -n "$DIR" ] || [ -n "$ZIP" ] || die "one of --dir=<dir> or --zip=<file> is required"
[ -z "$DIR" ] || [ -z "$ZIP" ] || die "--dir and --zip are mutually exclusive"

load_baseline
PY="$(python_cmd)"

CLEANUP=""
trap '[ -z "$CLEANUP" ] || rm -rf "$CLEANUP"' EXIT

if [ -n "$ZIP" ]; then
  [ -f "$ZIP" ] || die "no such file: $ZIP"
  CLEANUP="$(mktemp -d)"; DIR="$CLEANUP"
  log "extracting $(basename "$ZIP")"
  # The exact-member-set assertion used to live only in package.sh, so this
  # entry point - the one the docs point users at for a FINISHED package -
  # accepted extra root-level members (REVIEW.md R1-13). It is enforced here now,
  # which means both entry points enforce it.
  "$PY" - "$ZIP" "$DIR" "$THORIP_LIBRARY_NAME" <<'PY'
import os, sys, zipfile
src, dest, lib = sys.argv[1], sys.argv[2], sys.argv[3]
expected = {lib, "meta.json"}
with zipfile.ZipFile(src) as z:
    names = z.namelist()
    for name in names:
        # Refuse path traversal / nested dirs: ADPKG members live at the root.
        if name != os.path.basename(name) or name in ("", ".", ".."):
            sys.exit("FAIL: zip member %r is not a plain root-level file" % name)
    bad = z.testzip()
    if bad:
        sys.exit("FAIL: corrupt member in zip: %s" % bad)
    if set(names) != expected:
        sys.exit("FAIL: zip members are %s, expected exactly %s. An AdrenoTools "
                 "package must contain the driver and meta.json and nothing "
                 "else; extra members mean the package was rebuilt or tampered "
                 "with." % (sorted(names), sorted(expected)))
    z.extractall(dest)
print("zip members OK: %s" % ", ".join(sorted(names)))
PY
fi

SO="$DIR/$THORIP_LIBRARY_NAME"
META="$DIR/meta.json"

log "validating package in $DIR"

# --- 1. the two required members exist, and nothing unexpected does ----------
[ -f "$SO" ] || die "missing $THORIP_LIBRARY_NAME in $DIR" \
    "AdrenoTools loads the driver by this exact filename."
[ -f "$META" ] || die "missing meta.json in $DIR"

# --- 2. the ELF itself -------------------------------------------------------
"$PY" "$SCRIPTS_DIR/elfcheck.py" \
      --soname "$THORIP_LIBRARY_NAME" \
      --export vk_icdGetInstanceProcAddr \
      "$SO" \
  || die "ELF validation failed for $SO" \
         "Filename, DT_SONAME and architecture must all agree (STATUS W5)."
ok "ELF: aarch64 ET_DYN, DT_SONAME=$THORIP_LIBRARY_NAME, exports vk_icdGetInstanceProcAddr"

# --- 3. meta.json, and its agreement with the ELF ----------------------------
"$PY" - "$META" "$THORIP_LIBRARY_NAME" "$THORIP_VENDOR" "$THORIP_MIN_API" \
        "$PLATFORM_SDK_VERSION" "$THORIP_META_SCHEMA_VERSION" <<'PY'
import io, json, sys

meta_path, lib_name, vendor, min_api, sdk_version, schema_version = sys.argv[1:7]
problems = []

try:
    obj = json.loads(io.open(meta_path, encoding="utf-8").read())
except ValueError as exc:
    sys.exit("FAIL: meta.json is not valid JSON: %s" % exc)
if not isinstance(obj, dict):
    sys.exit("FAIL: meta.json top level must be an object")

required = ["schemaVersion", "name", "author", "packageVersion",
            "vendor", "driverVersion", "minApi"]
for key in required:
    if key not in obj:
        problems.append("missing required key %r" % key)

# libraryName is optional in the ADPKG schema but mandatory for thorip, because
# it is the field the soname cross-check compares against.
if "libraryName" not in obj:
    problems.append("missing 'libraryName'; thorip requires it so that the "
                    "soname cross-check has something to compare")
elif obj["libraryName"] != lib_name:
    problems.append("libraryName is %r but the packaged library is %r "
                    "(STATUS W5: these must be identical)"
                    % (obj["libraryName"], lib_name))

if obj.get("vendor") != vendor:
    problems.append("vendor is %r, expected %r" % (obj.get("vendor"), vendor))

for key in ("schemaVersion", "minApi"):
    val = obj.get(key)
    if not isinstance(val, int) or isinstance(val, bool):
        problems.append("%s must be a JSON number, got %r" % (key, val))

if isinstance(obj.get("schemaVersion"), int) and \
        obj["schemaVersion"] != int(schema_version):
    problems.append("schemaVersion is %r, BASELINE.env pins %s"
                    % (obj["schemaVersion"], schema_version))

if isinstance(obj.get("minApi"), int):
    api = obj["minApi"]
    if api != int(min_api):
        problems.append("minApi is %d, BASELINE.env pins %s" % (api, min_api))
    if api != int(sdk_version):
        problems.append("minApi (%d) != PLATFORM_SDK_VERSION (%s): the package "
                        "would be offered to systems older than the API the "
                        ".so was compiled against" % (api, sdk_version))
    # Android 13 == API 33 is the verified device baseline (PROJECT_BRIEF sec.1).
    # 28 is the floor PLAN sec.5.8 sets for the ADPKG schema.
    if not (28 <= api <= 33):
        problems.append("minApi %d is outside the sane range 28..33 for an "
                        "Android 13 target" % api)

# The fork must not smuggle its identity into a place AdrenoTools treats as the
# library name, and must not claim to be upstream Mesa's own release.
if obj.get("name") == "" or not isinstance(obj.get("name"), str):
    problems.append("name must be a non-empty string")
if "thorip" not in json.dumps(obj).lower():
    problems.append("nothing in meta.json identifies this as a thorip build; "
                    "a user could not tell it apart from another Turnip package")

if problems:
    for p in problems:
        print("FAIL: %s" % p, file=sys.stderr)
    sys.exit(1)

print("meta.json OK: name=%s packageVersion=%s minApi=%d libraryName=%s"
      % (obj["name"], obj["packageVersion"], obj["minApi"], obj["libraryName"]))
PY
ok "meta.json consistent with the built library"

# --- 4. stray files in a staged dir -----------------------------------------
# Anything that is neither a known non-packaged artifact nor a packaged member is
# a failure, not a warning: package.sh zips by explicit name, so a stray file
# here means the staging directory is not what the builder thinks it is
# (REVIEW.md R1-13).
if [ -z "$ZIP" ]; then
  extra="$(ls -A "$DIR" | grep -vxE "$THORIP_LIBRARY_NAME|meta.json|MANIFEST.txt|.*\.adpkg\.zip" || true)"
  if [ -n "$extra" ]; then
    die "unexpected file(s) in the staging directory $DIR:" \
        "$(echo "$extra" | tr '\n' ' ')" \
        "Only $THORIP_LIBRARY_NAME, meta.json, MANIFEST.txt and *.adpkg.zip" \
        "belong here. Remove the strays, or point --dir= at a clean output dir."
  fi
fi

ok "package validation passed"
