#!/usr/bin/env bash
# thorip shared shell helpers. Sourced by build.sh / package.sh /
# validate-package.sh / ab-test.sh. Not executable on its own.
#
# Every function here is written to fail loudly. There is no `|| true` anywhere
# in this project's patch-application or verification paths, by policy.

# Resolve repo root from this file's location, so scripts work from any cwd.
_common_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$_common_dir/../.." && pwd)"
SCRIPTS_DIR="$REPO_ROOT/scripts"
CONFIG_DIR="$REPO_ROOT/config"
PATCHES_DIR="$REPO_ROOT/patches"
TESTS_DIR="$REPO_ROOT/tests"

if [ -t 2 ] && [ -z "${NO_COLOR:-}" ]; then
  _C_RED=$'\033[31m'; _C_YEL=$'\033[33m'; _C_GRN=$'\033[32m'
  _C_BLD=$'\033[1m';  _C_OFF=$'\033[0m'
else
  _C_RED=''; _C_YEL=''; _C_GRN=''; _C_BLD=''; _C_OFF=''
fi

log()  { printf '%s==>%s %s\n' "$_C_BLD" "$_C_OFF" "$*" >&2; }
ok()   { printf '%s  ok%s %s\n' "$_C_GRN" "$_C_OFF" "$*" >&2; }
warn() { printf '%swarn:%s %s\n' "$_C_YEL" "$_C_OFF" "$*" >&2; }

# die <message...> - abort with an actionable error.
die() {
  printf '%serror:%s %s\n' "$_C_RED" "$_C_OFF" "$1" >&2
  shift || true
  while [ "$#" -gt 0 ]; do printf '       %s\n' "$1" >&2; shift; done
  exit 1
}

# ---------------------------------------------------------------------------
# Baseline pin
# ---------------------------------------------------------------------------

# load_baseline - source config/BASELINE.env and assert the required pins are
# present and well formed. Never allows an empty pin to become "latest".
load_baseline() {
  local env_file="$CONFIG_DIR/BASELINE.env"
  [ -f "$env_file" ] || die "missing $env_file" \
      "This file holds the pinned Mesa SHA and toolchain. It is mandatory." \
      "PLAN T0.1/T0.2 require it; the build refuses to guess."
  # shellcheck source=/dev/null
  . "$env_file"

  local missing=() v
  for v in MESA_MIRROR MESA_REMOTE MESA_FETCH_FROM MESA_COMMIT MESA_VERSION \
           MESA_ANCHOR_PATH MESA_ANCHOR_BLOB NDK_VERSION NDK_ZIP_URL \
           PLATFORM_SDK_VERSION CLANG_TRIPLE ANDROID_ABI MESON_VERSION \
           NINJA_VERSION THORIP_NAME THORIP_LIBRARY_NAME THORIP_VENDOR \
           THORIP_MIN_API THORIP_META_SCHEMA_VERSION; do
    [ -n "${!v:-}" ] || missing+=("$v")
  done
  if [ "${#missing[@]}" -gt 0 ]; then
    die "config/BASELINE.env has empty required variable(s): ${missing[*]}" \
        "Fill them in. The build will not substitute a default."
  fi

  case "$MESA_COMMIT" in
    *[!0-9a-f]* | "") die "MESA_COMMIT is not lowercase hex: '$MESA_COMMIT'" ;;
  esac
  [ "${#MESA_COMMIT}" -eq 40 ] || die \
      "MESA_COMMIT must be a full 40-character SHA, got ${#MESA_COMMIT} chars" \
      "Abbreviated SHAs are ambiguous and PLAN T0.1 forbids them."

  [ "$THORIP_MIN_API" = "$PLATFORM_SDK_VERSION" ] || die \
      "THORIP_MIN_API ($THORIP_MIN_API) != PLATFORM_SDK_VERSION ($PLATFORM_SDK_VERSION)" \
      "meta.json minApi must match the API the .so was actually compiled against," \
      "or AdrenoTools will offer the driver to systems it cannot run on."

  case "$MESA_FETCH_FROM" in
    mirror)   MESA_FETCH_URL="$MESA_MIRROR" ;;
    upstream) MESA_FETCH_URL="$MESA_REMOTE" ;;
    *) die "MESA_FETCH_FROM must be 'mirror' or 'upstream', got '$MESA_FETCH_FROM'" ;;
  esac
  export MESA_FETCH_URL
}

# ---------------------------------------------------------------------------
# Prerequisites
# ---------------------------------------------------------------------------

# need_cmd <command> <how-to-install...>
need_cmd() {
  local cmd="$1"; shift
  command -v "$cmd" >/dev/null 2>&1 || die \
      "required command '$cmd' not found on PATH" "$@"
}

# python_cmd - echo a usable python3, or die.
python_cmd() {
  local p
  for p in python3 python; do
    if command -v "$p" >/dev/null 2>&1 && \
       "$p" -c 'import sys; sys.exit(0 if sys.version_info[0]==3 else 1)' 2>/dev/null; then
      printf '%s\n' "$p"; return 0
    fi
  done
  die "no Python 3 interpreter found (tried python3, python)" \
      "Mesa's build needs Python 3 plus the 'mako' module."
}

# ---------------------------------------------------------------------------
# Patch series parsing
# ---------------------------------------------------------------------------

# IMPORTANT, and the subject of REVIEW.md R1-4: the `die` calls in the two
# readers below CANNOT abort the caller when the reader is invoked inside a
# command substitution that feeds a heredoc. `exit 1` ends only the subshell, and
# `set -e` does not propagate out of `$( )` in that position. They are kept
# because they emit a useful diagnostic, but they are NOT the guard. A caller that
# needs the build to stop must assert existence itself - scripts/build.sh now
# calls assert_series_files() before reading either file. A plain assignment such
# as `text="$(read_series)"` DOES honour set -e and is the safe way to capture.
assert_series_files() {
  [ -f "$PATCHES_DIR/series" ] || die "missing $PATCHES_DIR/series" \
      "This file defines the default-applied patch list."
  [ -f "$PATCHES_DIR/series.arms" ] || die "missing $PATCHES_DIR/series.arms" \
      "Opt-in arms are resolved from this file; --with= cannot work without it."
}

# read_series - print default-applied patch filenames, one per line.
read_series() {
  local f="$PATCHES_DIR/series"
  [ -f "$f" ] || die "missing $PATCHES_DIR/series"
  sed -e 's/#.*$//' -e 's/[[:space:]]*$//' "$f" | grep -v '^[[:space:]]*$' || true
}

# read_arms - print "<group> <filename>" for each opt-in arm, one per line.
read_arms() {
  local f="$PATCHES_DIR/series.arms"
  [ -f "$f" ] || die "missing $PATCHES_DIR/series.arms"
  sed -e 's/#.*$//' -e 's/[[:space:]]*$//' "$f" | grep -v '^[[:space:]]*$' || true
}

# arm_group <NNNN> - print the mutual-exclusion group of arm NNNN, or empty.
arm_group() {
  local num="$1" g file
  while read -r g file; do
    case "$file" in "$num"-*) printf '%s\n' "$g"; return 0 ;; esac
  done <<EOF
$(read_arms)
EOF
  return 1
}

# resolve_patch <NNNN> - print the patch filename for a number, searching the
# default series then the arms. Dies if ambiguous, missing, or .PROPOSED.
resolve_patch() {
  local num="$1" hits=() f g
  while read -r f; do
    case "$f" in "$num"-*) hits+=("$f") ;; esac
  done <<EOF
$(read_series)
EOF
  while read -r g f; do
    case "$f" in "$num"-*) hits+=("$f") ;; esac
  done <<EOF
$(read_arms)
EOF

  if [ "${#hits[@]}" -eq 0 ]; then
    local proposed
    proposed="$(ls "$PATCHES_DIR" 2>/dev/null | grep "^$num-.*\.PROPOSED$" || true)"
    if [ -n "$proposed" ]; then
      die "patch $num exists only as $proposed" \
          "A .PROPOSED patch has NOT been verified against the pinned upstream" \
          "tree and must not be applied blind. Verify it first, rename it to" \
          "drop .PROPOSED, and add it to patches/series.arms."
    fi
    die "no patch numbered $num in patches/series or patches/series.arms" \
        "Available arms:" "$(read_arms | sed 's/^/         /')"
  fi
  [ "${#hits[@]}" -eq 1 ] || die \
      "patch number $num is ambiguous: ${hits[*]}"
  printf '%s\n' "${hits[0]}"
}

# assert_patch_file <filename> - the file must exist and not be .PROPOSED.
assert_patch_file() {
  local f="$1"
  case "$f" in
    *.PROPOSED) die "refusing to apply $f" \
        "Patches ending in .PROPOSED are unverified against upstream." ;;
  esac
  [ -f "$PATCHES_DIR/$f" ] || die \
      "patch listed in a series file does not exist: patches/$f"
}

# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------

sha256_of() {
  local f="$1"
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$f" | awk '{print $1}'
  elif command -v shasum   >/dev/null 2>&1; then shasum -a 256 "$f" | awk '{print $1}'
  else "$(python_cmd)" -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$f"
  fi
}

utc_now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
