#!/usr/bin/env bash
#
# thorip - one-command reproducible build of libvulkan_freedreno.so (arm64-v8a)
# for the AYN Thor Pro (Adreno 740 / a740 / GEN7) plus an AdrenoTools .adpkg.zip.
#
#   scripts/build.sh                  default build (see patches/series)
#   scripts/build.sh --baseline       zero patches, out/baseline/   (PLAN T0.3)
#   scripts/build.sh --with=0104      default series + opt-in arm 0104
#   scripts/build.sh --only=0102      ONLY patch 0102, ignore series
#   scripts/build.sh --exclude=0101   default series minus 0101
#   scripts/build.sh --verify-patches apply + validate, do not compile
#   scripts/build.sh --incremental    skip the clean; NOT a reproducible build
#
# Artifacts are written OUTSIDE the repo by default, because PROJECT_BRIEF sec.7
# permits only six directories in the repo root. Default is a sibling directory
# next to the repo; override with THORIP_OUT or --out=. The absolute path is
# printed at the end of every build.
#
# Run it inside Docker (deterministic, preferred) or WSL2. On Windows use
# scripts/thorip.ps1, which shells into one of those for you.
# --- END USAGE ---
set -euo pipefail

_lib="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib"
# shellcheck source=lib/common.sh
. "$_lib/common.sh"
# shellcheck source=lib/ndk.sh
. "$_lib/ndk.sh"
# shellcheck source=lib/manifest.sh
. "$_lib/manifest.sh"

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------
MODE="default"          # default | baseline | only
ONLY_NUM=""
WITH_NUMS=()
EXCLUDE_NUMS=()
VERIFY_ONLY=0
DO_PACKAGE=1
INCREMENTAL=0
JOBS="${JOBS:-$( (command -v nproc >/dev/null && nproc) || echo 4)}"

# Artifacts live OUTSIDE the repo: PROJECT_BRIEF sec.7 sanctions exactly six
# directories in the root, and out/ and .work/ are not among them. Defaults are
# siblings of the repo rather than a deep cache path, so a Windows user can still
# find the .adpkg.zip (REVIEW.md R1-23).
_repo_parent="$(cd "$REPO_ROOT/.." && pwd)"
OUT_ROOT="${THORIP_OUT:-$_repo_parent/thorip-out}"
WORK_ROOT="${THORIP_WORK:-$_repo_parent/thorip-work}"

# Print the header block up to the END USAGE sentinel. Using a sentinel rather
# than a hardcoded line range, which used to run past the comments and print
# shell source (REVIEW.md R1-17).
usage() {
  awk 'NR==1{next} /^# --- END USAGE ---$/{exit} {sub(/^# ?/,""); print}' \
      "${BASH_SOURCE[0]}"
  exit 0
}

for arg in "$@"; do
  case "$arg" in
    --baseline)        MODE="baseline" ;;
    --only=*)          MODE="only"; ONLY_NUM="${arg#*=}" ;;
    --with=*)          WITH_NUMS+=("${arg#*=}") ;;
    --exclude=*)       EXCLUDE_NUMS+=("${arg#*=}") ;;
    --verify-patches)  VERIFY_ONLY=1 ;;
    --no-package)      DO_PACKAGE=0 ;;
    --incremental)     INCREMENTAL=1 ;;
    --jobs=*)          JOBS="${arg#*=}" ;;
    --out=*)           OUT_ROOT="${arg#*=}" ;;
    -h|--help)         usage ;;
    *) die "unknown argument: $arg" "Run '$0 --help' for usage." ;;
  esac
done

# --out= reaches `rm -rf` further down, so validate it (REVIEW.md R1-10).
[ -n "$OUT_ROOT" ] || die "--out= was given an empty value" \
    "OUT_ROOT is used to build a path that is then deleted with 'rm -rf'." \
    "Refusing to operate on a root-relative path."
case "$OUT_ROOT" in
  /) die "--out=/ is refused: OUT_ROOT must not be the filesystem root" ;;
  /*|./*|../*) : ;;
  *) die "--out=$OUT_ROOT is not a path this script will accept" \
         "Give an absolute path, or one starting with ./ or ../" ;;
esac

if [ "$MODE" = "baseline" ] && { [ "${#WITH_NUMS[@]}" -gt 0 ] || [ -n "$ONLY_NUM" ]; }; then
  die "--baseline means zero patches; it cannot be combined with --with/--only" \
      "PLAN T0.3 defines --baseline as the unmodified upstream reference build."
fi
if [ "$MODE" = "only" ] && [ "${#WITH_NUMS[@]}" -gt 0 ]; then
  die "--only=NNNN already selects exactly one patch; drop --with"
fi
if [ "$INCREMENTAL" = 1 ] && [ "$MODE" = "baseline" ]; then
  die "--incremental is refused with --baseline"       "The baseline is the reference every measurement compares against, so it"       "must be a clean, reproducible build (PLAN T0.3/T0.4)."
fi

# --exclude= only filters patches/series, so it is silently meaningless in the
# other two modes. Say so rather than accepting it and ignoring it (R1-9).
if [ "${#EXCLUDE_NUMS[@]}" -gt 0 ] && [ "$MODE" != "default" ]; then
  die "--exclude= has no effect in $MODE mode" \
      "It filters patches/series, which --baseline ignores entirely and" \
      "--only= replaces. Drop --exclude=, or drop --baseline/--only."
fi

# At most ONE arm per build, regardless of which group it belongs to.
#
# This is stricter than the group column in patches/series.arms, and the
# stricter rule is the correct one. MEASURED, not assumed: all 20 ordered pairs
# of the five arms were applied back to back against a pristine checkout of the
# pinned SHA, and every single pair failed on the second patch. That is because
# every arm inserts at the same anchor (immediately before the closing </device>
# in 00-turnip-defaults.conf), so any two of them conflict textually even when
# they belong to different groups and are semantically independent.
#
# Checked here, before the prerequisite and toolchain checks, so the refusal
# works on a host with no NDK and is testable offline.
if [ "${#WITH_NUMS[@]}" -gt 1 ]; then
  die "only one --with= arm may be applied per build (got: ${WITH_NUMS[*]})" \
      "All arms insert at the same anchor in a single XML file, so any two of" \
      "them conflict textually - this was verified for all 20 ordered pairs." \
      "" \
      "To compare two arms, build them as SEPARATE packages and A/B those:" \
      "  scripts/build.sh --with=${WITH_NUMS[0]}" \
      "  scripts/build.sh --with=${WITH_NUMS[1]}" \
      "That is the paired-build method in PLAN section 6.4(c), and it is the" \
      "only method that works for a user without root." \
      "" \
      "To test a genuine COMBINATION of two settings, write one new patch that" \
      "sets both options. Do not try to stack two arms."
fi

load_baseline
PY="$(python_cmd)"

# Pure filesystem check, so do it before the toolchain work: there is no point
# provisioning a 747 MiB NDK only to find the patch list missing. Also makes the
# guard reachable, and therefore testable, on a host with no toolchain (R1-4).
assert_series_files

# ---------------------------------------------------------------------------
# Prerequisites
# ---------------------------------------------------------------------------
log "checking prerequisites"
need_cmd git    "Install git. In the thorip container it is preinstalled."
need_cmd curl   "Install curl (used to download the pinned Android NDK)."
need_cmd unzip  "Install unzip (the NDK ships as a .zip)."
need_cmd meson  "Install meson >= 1.4.0 (Mesa 26.2 requires it)." \
                "Preferred: pip install 'meson==$MESON_VERSION'" \
                "Or build inside the container: scripts/thorip.ps1 (Windows) or" \
                "docker build -f scripts/Dockerfile -t thorip:pinned scripts/"
need_cmd ninja  "Install ninja. Preferred: pip install 'ninja==$NINJA_VERSION'"
"$PY" -c 'import mako' 2>/dev/null || die \
    "Python module 'mako' is missing" \
    "Mesa's generators require it: pip install 'mako==${MAKO_VERSION:-1.3.10}'"

MESON_HAVE="$(meson --version 2>/dev/null || echo 0)"
"$PY" - "$MESON_HAVE" <<'PY' || die "meson >= 1.4.0 required, found $MESON_HAVE"
import sys
def t(s):
    out=[]
    for p in s.split("."):
        n="".join(c for c in p if c.isdigit())
        out.append(int(n) if n else 0)
    return tuple(out+[0,0])[:3]
sys.exit(0 if t(sys.argv[1]) >= (1,4,0) else 1)
PY
ok "meson $MESON_HAVE, ninja $(ninja --version), python $("$PY" -c 'import platform;print(platform.python_version())')"

# ---------------------------------------------------------------------------
# Android NDK  (implementation in scripts/lib/ndk.sh)
# ---------------------------------------------------------------------------
provision_ndk

# ---------------------------------------------------------------------------
# Mesa source at the pinned SHA
# ---------------------------------------------------------------------------
SRC="$WORK_ROOT/mesa"
log "fetching Mesa at pinned SHA $MESA_COMMIT from $MESA_FETCH_URL"
if [ ! -d "$SRC/.git" ]; then
  mkdir -p "$SRC"; git -C "$SRC" init -q
  git -C "$SRC" remote add origin "$MESA_FETCH_URL"
fi
git -C "$SRC" config core.autocrlf false
git -C "$SRC" config core.eol lf
git -C "$SRC" config advice.detachedHead false
git -C "$SRC" config user.name  "thorip build"
git -C "$SRC" config user.email "thorip@invalid.local"

if ! git -C "$SRC" cat-file -e "$MESA_COMMIT^{commit}" 2>/dev/null; then
  # Fetch the exact object. GitHub permits fetching an arbitrary reachable SHA.
  git -C "$SRC" fetch --depth 1 origin "$MESA_COMMIT" \
    || git -C "$SRC" fetch origin "$MESA_COMMIT" \
    || die "could not fetch $MESA_COMMIT from $MESA_FETCH_URL" \
           "If the mirror is unavailable, set MESA_FETCH_FROM=upstream in" \
           "config/BASELINE.env (note gitlab.freedesktop.org may be Anubis-blocked)."
fi
git -C "$SRC" am --abort >/dev/null 2>&1 || true
git -C "$SRC" checkout -q --detach "$MESA_COMMIT"
git -C "$SRC" reset -q --hard "$MESA_COMMIT"
# `clean -qxdf` is what makes a build reproducible, and it is also what makes
# ab-test.sh compile Mesa twice from scratch for a five-line XML difference
# (REVIEW.md R1-16). --incremental trades the guarantee away, and the manifest
# records that it did so, so no measurement can silently cite a dirty tree.
if [ "$INCREMENTAL" = 1 ]; then
  if [ "$MODE" = "baseline" ]; then
    die "--incremental is refused with --baseline" \
        "The baseline is the reference every measurement compares against;" \
        "it must be a clean build (PLAN T0.3/T0.4)."
  fi
  warn "--incremental: skipping 'git clean' and reusing the build directory."
  warn "This build is NOT reproducible and will be labelled so in MANIFEST.txt."
else
  git -C "$SRC" clean -qxdf
fi

HEAD_SHA="$(git -C "$SRC" rev-parse HEAD)"
[ "$HEAD_SHA" = "$MESA_COMMIT" ] || die "checked-out SHA $HEAD_SHA != pinned $MESA_COMMIT"
TREE_VERSION="$(cat "$SRC/VERSION")"
[ "$TREE_VERSION" = "$MESA_VERSION" ] || die \
    "pinned SHA reports VERSION '$TREE_VERSION' but BASELINE.env says '$MESA_VERSION'" \
    "One of the two is wrong. Do not proceed with an unidentified baseline."
ok "Mesa $TREE_VERSION @ $HEAD_SHA"

# Assert the file every arm patches has not been reshuffled upstream.
ANCHOR_BLOB_ACTUAL="$(git -C "$SRC" rev-parse "HEAD:$MESA_ANCHOR_PATH")"
[ "$ANCHOR_BLOB_ACTUAL" = "$MESA_ANCHOR_BLOB" ] || die \
    "anchor blob mismatch for $MESA_ANCHOR_PATH" \
    "expected $MESA_ANCHOR_BLOB" "got      $ANCHOR_BLOB_ACTUAL" \
    "Every patch in patches/series.arms edits this file. Re-verify the series" \
    "against the new content before touching MESA_ANCHOR_BLOB."
ok "anchor blob verified: $MESA_ANCHOR_PATH @ $ANCHOR_BLOB_ACTUAL"

# ---------------------------------------------------------------------------
# Build the patch list
# ---------------------------------------------------------------------------
PATCH_LIST=()
BUILD_LABEL="default"

case "$MODE" in
  baseline)
    BUILD_LABEL="baseline"
    ;;
  only)
    f="$(resolve_patch "$ONLY_NUM")"; assert_patch_file "$f"
    PATCH_LIST+=("$f"); BUILD_LABEL="only-$ONLY_NUM"
    ;;
  default)
    # Assert the series files exist HERE rather than relying on the guard inside
    # read_series(). That guard's `die` runs in a command-substitution subshell,
    # and `set -e` does not propagate out of a command substitution used in a
    # heredoc body, so it printed an error and the build carried on with an empty
    # patch list - shipping an unmodified upstream build labelled "default"
    # (REVIEW.md R1-4). A plain assignment, by contrast, does honour set -e.
    [ -f "$PATCHES_DIR/series" ] || die \
        "missing $PATCHES_DIR/series" \
        "This file defines the default-applied patch list. Without it the build" \
        "would silently produce unmodified upstream Turnip labelled 'default'," \
        "which is indistinguishable from a real thorip build once packaged." \
        "Restore the file, or use --baseline if an upstream build is what you want."
    [ -f "$PATCHES_DIR/series.arms" ] || die \
        "missing $PATCHES_DIR/series.arms" \
        "Opt-in arms are resolved from this file; --with= cannot work without it."

    series_text="$(read_series)"
    matched_excludes=""
    while read -r f; do
      [ -n "$f" ] || continue
      skip=0
      for ex in ${EXCLUDE_NUMS+"${EXCLUDE_NUMS[@]}"}; do
        case "$f" in "$ex"-*) skip=1; matched_excludes="$matched_excludes $ex"
                     warn "excluding patch $f" ;; esac
      done
      [ "$skip" = 1 ] && continue
      assert_patch_file "$f"; PATCH_LIST+=("$f")
    done <<< "$series_text"

    # An --exclude= that matched nothing is almost always a typo or a stale
    # reference; silently doing nothing is the wrong response (R1-9).
    for ex in ${EXCLUDE_NUMS+"${EXCLUDE_NUMS[@]}"}; do
      case " $matched_excludes " in
        *" $ex "*) : ;;
        *) warn "--exclude=$ex matched no entry in patches/series (which currently has ${#PATCH_LIST[@]} usable entr$([ "${#PATCH_LIST[@]}" -eq 1 ] && echo y || echo ies)); check the number" ;;
      esac
    done
    # The opt-in arm, if any. The >1 case was already refused above.
    for num in ${WITH_NUMS+"${WITH_NUMS[@]}"}; do
      f="$(resolve_patch "$num")"; assert_patch_file "$f"
      g="$(arm_group "$num" || true)"
      log "arm $num selected (experiment group: ${g:-none})"
      PATCH_LIST+=("$f"); BUILD_LABEL="$num"
    done
    ;;
esac

if [ "${#PATCH_LIST[@]}" -eq 0 ]; then
  if [ "$MODE" = "baseline" ]; then
    ok "baseline build: applying zero patches, as intended"
  else
    warn "patches/series is empty and no --with= given, so this build is"
    warn "byte-for-byte upstream behaviour. That is the documented default"
    warn "(see patches/series). Use --with=NNNN to build an A/B arm."
  fi
else
  # ------------------------------------------------------------------------
  # W3 backstop: assert the pre-image blob of EVERY path EVERY selected patch
  # touches, before applying anything.
  #
  # The old check covered exactly one file (MESA_ANCHOR_BLOB above) and held only
  # because every patch happened to touch that file. A multi-file patch - which
  # every C patch is - would have had its remaining paths guarded by nothing but
  # a path-membership list, so a plausible-but-invented path carrying a
  # confabulated hunk could reach `git am` unchallenged. STATUS W3 calls that the
  # highest-probability failure mode of this project.
  #
  # Patches carry full 40-char pre-image blobs (git format-patch --full-index),
  # so this is an exact check: a confabulated path fails because rev-parse cannot
  # resolve it, and a real path whose content was guessed at fails because the
  # blob differs. Neither failure depends on a human noticing.
  log "verifying pre-image blobs for every path in ${#PATCH_LIST[@]} patch(es)"
  for f in "${PATCH_LIST[@]}"; do
    while read -r want path; do
      [ -n "$path" ] || continue
      if [ "$want" = "NEW" ]; then
        if git -C "$SRC" cat-file -e "HEAD:$path" 2>/dev/null; then
          die "patches/$f adds $path as a NEW file, but it already exists upstream" \
              "Either the patch is stale or the path is wrong."
        fi
        ok "  new file (absent upstream, as expected): $path"
        continue
      fi
      got="$(git -C "$SRC" rev-parse "HEAD:$path" 2>/dev/null || true)"
      if [ -z "$got" ]; then
        die "patches/$f touches $path, which does NOT EXIST at $MESA_COMMIT" \
            "This is the STATUS W3 failure mode: an invented or misremembered" \
            "Mesa path. Confirm the real path with:" \
            "  git -C '$SRC' ls-tree -r --name-only HEAD -- $(dirname "$path")"
      fi
      [ "$got" = "$want" ] || die \
          "pre-image blob mismatch for $path (from patches/$f)" \
          "patch expects $want" \
          "tree has      $got" \
          "The patch was generated against different content than the pinned" \
          "tree holds. Regenerate it against $MESA_COMMIT; do not force it."
      ok "  blob verified: $path @ $got"
    done <<< "$("$PY" "$SCRIPTS_DIR/patch_paths.py" "$PATCHES_DIR/$f")"
  done

  log "applying ${#PATCH_LIST[@]} patch(es) with git am --3way"
  for f in "${PATCH_LIST[@]}"; do
    # No '|| true' here, ever: a patch that does not apply is a build failure.
    if ! git -C "$SRC" am --3way "$PATCHES_DIR/$f" >/dev/null 2>&1; then
      git -C "$SRC" am --abort >/dev/null 2>&1 || true
      die "patch failed to apply: patches/$f" \
          "This is a hard failure, not a warning (PLAN T0.6)." \
          "The pinned tree is $MESA_VERSION @ $MESA_COMMIT." \
          "Reproduce and inspect with:" \
          "  git -C '$SRC' apply --check -v '$PATCHES_DIR/$f'"
    fi
    ok "applied $f"
  done
fi

# Sanity: the driconf XML must still parse and use only declared options,
# otherwise the failure would surface much later as a confusing meson error.
"$PY" "$TESTS_DIR/check_driconf.py" \
    --conf "$SRC/$MESA_ANCHOR_PATH" \
    --declared "$SRC/src/freedreno/vulkan/tu_drirc_gen.py" \
  || die "post-patch driconf validation failed" \
         "The patched $MESA_ANCHOR_PATH is malformed or uses an undeclared option." \
         "Mesa's own drirc_validate() would also reject it at build time."
ok "patched driconf XML is well-formed and uses only declared options"

if [ "$VERIFY_ONLY" = 1 ]; then
  ok "--verify-patches: patches applied and validated; skipping compile"
  git -C "$SRC" log --oneline "$MESA_COMMIT..HEAD" >&2 || true
  exit 0
fi

# ---------------------------------------------------------------------------
# Configure and compile
# ---------------------------------------------------------------------------
BUILD_DIR="$SRC/build-thorip"
[ "$INCREMENTAL" = 1 ] || rm -rf "$BUILD_DIR"

CROSS="$WORK_ROOT/android-aarch64-cross.meson"
sed -e "s|@NDK_BIN@|$NDK_BIN|g" \
    -e "s|@CLANG_TRIPLE@|$CLANG_TRIPLE|g" \
    -e "s|@SDK_VERSION@|$PLATFORM_SDK_VERSION|g" \
    "$CONFIG_DIR/android-aarch64-cross.meson.in" > "$CROSS"
grep -q '@[A-Z_]*@' "$CROSS" && die "unsubstituted placeholder left in $CROSS"
ok "generated meson cross file $CROSS"

# NOTE (verified, PLAN sec.0.5 / sec.5.6): -Dshader-cache-default does NOT re-enable
# the on-disk shader cache on Android. src/util/disk_cache_os.c sets
# `disable_by_default = true` under `#if defined(SHADER_CACHE_DISABLE_BY_DEFAULT)
# || DETECT_OS_ANDROID`, so the Android arm of that #if fires regardless of the
# meson option. The cache is enabled at RUNTIME instead, via the property
# mesa.shader.cache.disable=false plus mesa.shader.cache.dir=<writable path>,
# exactly as upstream's own comment in that function documents. See
# docs/TUNING.md sec.5. That is why thorip carries no disk-cache source patch.
#
# NOTE (verified): -Dfreedreno-kmds=kgsl is mandatory here. AdrenoTools drivers
# talk to KGSL, not DRM/MSM (STATUS W5). meson.options lists 'kgsl' among the
# choices for freedreno-kmds, whose default value is ['msm'].
MESON_ARGS=(
  --cross-file "$CROSS"
  -Dbuildtype=release
  -Dstrip=true
  -Dplatforms=android
  "-Dplatform-sdk-version=$PLATFORM_SDK_VERSION"
  -Dandroid-stub=true
  -Dgallium-drivers=
  -Dvulkan-drivers=freedreno
  -Dfreedreno-kmds=kgsl
  -Degl=disabled
  -Dgles1=disabled
  -Dgles2=disabled
  -Dglx=disabled
  -Dllvm=disabled
  -Dandroid-libbacktrace=disabled
  -Dvideo-codecs=
)
# Deliberately NOT passed: -Dvulkan-beta. Its upstream default is false, and
# turning it on would advertise provisional extensions that Eden might then use,
# which is a behaviour change with no measurement behind it. Every flag above is
# either a build-dependency choice or required for this target; none of them
# changes driver behaviour relative to upstream defaults.

log "meson setup"
if [ "$INCREMENTAL" = 1 ] && [ -f "$BUILD_DIR/build.ninja" ]; then
  ok "reusing existing build directory (--incremental)"
else
  ( cd "$SRC" && meson setup "$BUILD_DIR" "${MESON_ARGS[@]}" ) \
    || die "meson setup failed" \
           "Full log: $BUILD_DIR/meson-logs/meson-log.txt"
fi

log "ninja (-j$JOBS)"
ninja -C "$BUILD_DIR" -j "$JOBS" \
  || die "compile failed" "See the ninja output above."

SO_SRC="$BUILD_DIR/src/freedreno/vulkan/libvulkan_freedreno.so"
[ -f "$SO_SRC" ] || die "expected output not produced: $SO_SRC" \
    "Look for it with: find '$BUILD_DIR' -name 'libvulkan_freedreno*'"

# ---------------------------------------------------------------------------
# Verify the artifact
# ---------------------------------------------------------------------------
log "verifying built library"
"$PY" "$SCRIPTS_DIR/elfcheck.py" \
      --soname "$THORIP_LIBRARY_NAME" \
      --export vk_icdGetInstanceProcAddr \
      "$SO_SRC" \
  || die "the built .so failed ELF validation (see above)"

# ---------------------------------------------------------------------------
# Stage output + manifest
# ---------------------------------------------------------------------------
OUT_DIR="$OUT_ROOT/$BUILD_LABEL"
rm -rf "$OUT_DIR"; mkdir -p "$OUT_DIR"
cp "$SO_SRC" "$OUT_DIR/$THORIP_LIBRARY_NAME"
SO_SHA="$(sha256_of "$OUT_DIR/$THORIP_LIBRARY_NAME")"

MANIFEST="$OUT_DIR/MANIFEST.txt"
write_manifest "$MANIFEST"

ok "library : $OUT_DIR/$THORIP_LIBRARY_NAME"
ok "sha256  : $SO_SHA"
ok "manifest: $MANIFEST"

if [ "$DO_PACKAGE" = 1 ]; then
  "$SCRIPTS_DIR/package.sh" --from="$OUT_DIR" --label="$BUILD_LABEL" \
                            --mesa-version="$TREE_VERSION"
fi

# Artifacts are deliberately outside the repo (PROJECT_BRIEF sec.7), so print the
# absolute path prominently - a user must not have to guess where it went.
printf '\n' >&2
printf '%s========================================================%s\n' "$_C_BLD" "$_C_OFF" >&2
printf '%sthorip artifacts:%s %s\n' "$_C_BLD" "$_C_OFF" "$OUT_DIR" >&2
if [ "$DO_PACKAGE" = 1 ]; then
  for z in "$OUT_DIR"/*.adpkg.zip; do
    [ -f "$z" ] && printf '  package : %s\n' "$z" >&2
  done
fi
printf '  library : %s\n' "$OUT_DIR/$THORIP_LIBRARY_NAME" >&2
printf '  manifest: %s\n' "$MANIFEST" >&2
printf '%s========================================================%s\n' "$_C_BLD" "$_C_OFF" >&2

log "done"
