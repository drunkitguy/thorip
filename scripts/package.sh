#!/usr/bin/env bash
#
# thorip - build the AdrenoTools driver package (.adpkg.zip).
#
#   scripts/package.sh --from=out/default --label=default --mesa-version=26.2.0-rc3
#
# The zip contains exactly two members at its root:
#   libvulkan_freedreno.so
#   meta.json
# AdrenoTools resolves the library by meta.json "libraryName", which MUST stay
# libvulkan_freedreno.so (STATUS W5). Fork identity goes in "name",
# "description", "packageVersion" and the zip filename - never the soname.
#
set -euo pipefail

# shellcheck source=lib/common.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

FROM=""; LABEL=""; MESA_VER_IN=""
for arg in "$@"; do
  case "$arg" in
    --from=*)          FROM="${arg#*=}" ;;
    --label=*)         LABEL="${arg#*=}" ;;
    --mesa-version=*)  MESA_VER_IN="${arg#*=}" ;;
    -h|--help) sed -n '2,16p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $arg" ;;
  esac
done

[ -n "$FROM" ]  || die "--from=<dir> is required" \
    "It must be a directory containing a built libvulkan_freedreno.so," \
    "normally an out/<label>/ directory produced by scripts/build.sh."
[ -n "$LABEL" ] || die "--label=<name> is required (identifies the patch arm)"

load_baseline
PY="$(python_cmd)"
need_cmd zip "Install zip. In the thorip container it is preinstalled."

SO="$FROM/$THORIP_LIBRARY_NAME"
[ -f "$SO" ] || die "no $THORIP_LIBRARY_NAME in $FROM" \
    "Run scripts/build.sh first."

MESA_VER="${MESA_VER_IN:-$MESA_VERSION}"
DATE="$(date -u +%Y%m%d)"
SHORT_SHA="${MESA_COMMIT:0:12}"

# packageVersion carries the patch-arm identity so a user can tell two builds
# apart from inside the Eden driver picker (PLAN sec.5.8).
PACKAGE_VERSION="${MESA_VER}-${LABEL}-${DATE}-${SHORT_SHA}"
DRIVER_VERSION="$MESA_VER"
ZIP_NAME="thorip-${PACKAGE_VERSION}.adpkg.zip"

# "name" carries the arm too, not just packageVersion. Planner ruling: whether an
# emulator's driver picker surfaces packageVersion is UNVERIFIED, and the primary
# A/B mechanism is paired builds - so a tester who cannot tell two installed
# drivers apart mid-test silently invalidates the run. "name" is the ADPKG
# human-readable label, so the arm goes there as well. MANIFEST.txt sha256
# remains the authoritative identity; "name" only has to be unambiguous to a
# human holding the device.
PACKAGE_NAME="${THORIP_NAME}-${LABEL}"

DESCRIPTION="thorip: Mesa Turnip $MESA_VER for Adreno 740 (a740/GEN7, SD8Gen2), \
built for the AYN Thor Pro. Patch arm: $LABEL. Upstream $SHORT_SHA. \
UNMEASURED: no performance claim is made or implied."

log "writing meta.json"
"$PY" "$SCRIPTS_DIR/gen_meta.py" \
      --template       "$CONFIG_DIR/meta.json.in" \
      --out            "$FROM/meta.json" \
      --schema-version "$THORIP_META_SCHEMA_VERSION" \
      --name           "$PACKAGE_NAME" \
      --description    "$DESCRIPTION" \
      --author         "${THORIP_AUTHOR:-thorip project}" \
      --package-version "$PACKAGE_VERSION" \
      --vendor         "$THORIP_VENDOR" \
      --driver-version "$DRIVER_VERSION" \
      --min-api        "$THORIP_MIN_API" \
      --library-name   "$THORIP_LIBRARY_NAME" \
  || die "failed to generate meta.json"

# Validate BEFORE zipping, so an invalid package is never produced at all.
"$SCRIPTS_DIR/validate-package.sh" --dir="$FROM" \
  || die "package validation failed; refusing to build $ZIP_NAME"

log "creating $ZIP_NAME"
ZIP_PATH="$FROM/$ZIP_NAME"
rm -f "$ZIP_PATH"
# -j strips paths so both members sit at the zip root, which is what
# AdrenoTools expects. -X drops extra timestamps/uid/gid for reproducibility.
( cd "$FROM" && zip -q -j -X "$ZIP_NAME" "$THORIP_LIBRARY_NAME" "meta.json" )
[ -f "$ZIP_PATH" ] || die "zip did not produce $ZIP_PATH"

log "verifying zip contents"
"$PY" - "$ZIP_PATH" "$THORIP_LIBRARY_NAME" <<'PY'
import sys, zipfile
path, lib = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(path) as z:
    names = z.namelist()
    bad = z.testzip()
if bad:
    sys.exit("FAIL: corrupt member in zip: %s" % bad)
expected = {lib, "meta.json"}
if set(names) != expected:
    sys.exit("FAIL: zip members are %s, expected exactly %s"
             % (sorted(names), sorted(expected)))
print("zip members OK: %s" % ", ".join(sorted(names)))
PY

ZIP_SHA="$(sha256_of "$ZIP_PATH")"
{
  echo
  echo "[package]"
  echo "zip                  : $ZIP_NAME"
  echo "zip sha256           : $ZIP_SHA"
  echo "packageVersion       : $PACKAGE_VERSION"
  echo "minApi               : $THORIP_MIN_API"
  echo "libraryName          : $THORIP_LIBRARY_NAME"
} >> "$FROM/MANIFEST.txt" 2>/dev/null || true

ok "package : $ZIP_PATH"
ok "sha256  : $ZIP_SHA"
