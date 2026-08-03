#!/usr/bin/env bash
#
# thorip - regenerate the paired KGSL timeline arms 0201 and 0203.
#
#   scripts/regen-kgsl-arms.sh [--src=<mesa checkout>]
#
# WHY THIS IS COMMITTED, AND WHY IT EMITS BOTH ARMS AT ONCE.
#
# Arm 0203 is arm 0201 with one compiled-in default flipped from false to true.
# That equality is the ENTIRE justification for 0203: it is what makes the
# A1-versus-B comparison in the measurement protocol a test of the sync
# implementation rather than of an unknown mixture of changes.
#
# Nothing checked that equality (REVIEW.md R7-32), and upstream MR !39751 is still
# under review - so the likeliest future edit here is "the MR was revised,
# regenerate 0201". Whoever does that by hand regenerates one patch and leaves the
# other carrying the old 56 KB. Both patches still apply, both blob gates still
# pass, the suite stays green because each patch is internally consistent, and
# A1-versus-B silently starts measuring the MR revision as well as the sync path.
# The A0-versus-A1 control cannot catch it, because A0 and A1 both come from 0201.
#
# This script makes that divergence IMPOSSIBLE BY CONSTRUCTION rather than merely
# detectable: both arms come from one code path, differing only in two
# parameters - the default token and the variant's own explanatory comment.
# Regenerating one arm regenerates both, always.
#
# tests/test_series.py::PairedArms still asserts the relationship, because a
# generator cannot stop someone hand-editing a patch file afterwards. Structural
# prevention plus after-the-fact detection; neither replaces the other.
#
# DETERMINISTIC: author and committer dates are pinned, so re-running this on the
# same inputs reproduces byte-identical patch files. That is what makes "the
# generator is the source of truth" a checkable claim instead of an assertion.
#
set -euo pipefail

_lib="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib"
# shellcheck source=lib/common.sh
. "$_lib/common.sh"

SRC=""
for arg in "$@"; do
  case "$arg" in
    --src=*) SRC="${arg#*=}" ;;
    -h|--help) sed -n '2,34p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $arg" ;;
  esac
done

load_baseline
PY="$(python_cmd)"
need_cmd git "Install git."
need_cmd curl "Install curl (used to fetch the upstream MR diff)."

# The upstream MR, pinned by content hash. Both the GitLab MR and the copy carried
# by whitebelyash/AdrenoToolsDrivers were fetched independently and are
# byte-identical; this is that content.
MR_SHA256="fff9242769d79fdad8633e8d9436d2f96ec3828641bdd009a33fde1a5e8d64f2"
MR_BYTES="46549"
MR_URL_PRIMARY="https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/39751.diff"
MR_URL_MIRROR="https://raw.githubusercontent.com/whitebelyash/AdrenoToolsDrivers/main/patches/39751.diff"

WORK="${THORIP_WORK:-$(cd "$REPO_ROOT/.." && pwd)/thorip-work}"
mkdir -p "$WORK"
MR_FILE="$WORK/mr39751.diff"

if [ ! -f "$MR_FILE" ] || [ "$(sha256_of "$MR_FILE")" != "$MR_SHA256" ]; then
  log "fetching upstream MR !39751"
  fetched=0
  for u in "$MR_URL_PRIMARY" "$MR_URL_MIRROR"; do
    if curl -fsL --retry 2 -o "$MR_FILE.part" "$u"; then
      mv "$MR_FILE.part" "$MR_FILE"; fetched=1
      ok "fetched from $u"; break
    fi
    warn "could not fetch $u"
  done
  [ "$fetched" = 1 ] || die "could not fetch MR !39751 from either source" \
      "Primary: $MR_URL_PRIMARY" "Mirror:  $MR_URL_MIRROR" \
      "Place the diff at $MR_FILE by hand if both are unreachable."
fi

got_sha="$(sha256_of "$MR_FILE")"
got_bytes="$(wc -c < "$MR_FILE" | tr -d ' ')"
[ "$got_sha" = "$MR_SHA256" ] || die \
    "MR !39751 content hash mismatch" "expected $MR_SHA256" "got      $got_sha" \
    "The MR has been revised upstream. That is a real event, not an error:" \
    "re-read the diff, update MR_SHA256 and MR_BYTES here, and re-verify BOTH" \
    "arms' headers - the ungated-hunk enumeration in 0201 may no longer be true."
[ "$got_bytes" = "$MR_BYTES" ] || die "MR byte count mismatch: $got_bytes != $MR_BYTES"
ok "MR !39751 verified: $got_bytes bytes, sha256 $got_sha"

# ---------------------------------------------------------------------------
# Mesa checkout at the pinned SHA
# ---------------------------------------------------------------------------
[ -n "$SRC" ] || SRC="$WORK/mesa"
# Accept a plain clone OR a git worktree. In a worktree .git is a FILE, not a
# directory, so testing for a directory rejected a perfectly good checkout.
if [ ! -d "$SRC" ] || ! git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1; then
  die "no usable Mesa checkout at $SRC" \
      "Run scripts/build.sh --verify-patches once to provision one, or pass" \
      "--src=<path to a Mesa clone or worktree containing $MESA_COMMIT>."
fi
git -C "$SRC" cat-file -e "$MESA_COMMIT^{commit}" 2>/dev/null || die \
    "$SRC does not contain the pinned commit $MESA_COMMIT" \
    "Fetch it: git -C '$SRC' fetch origin $MESA_COMMIT"

git -C "$SRC" config core.autocrlf false
git -C "$SRC" config core.eol lf
git -C "$SRC" config advice.detachedHead false
git -C "$SRC" config user.name  "thorip"
git -C "$SRC" config user.email "thorip@invalid.local"

KGSL="src/freedreno/vulkan/tu_knl_kgsl.cc"
TPL="$SCRIPTS_DIR/templates"

# Fixed timestamps make the commit SHA, and therefore the patch bytes,
# reproducible across runs.
export GIT_AUTHOR_DATE="2026-08-03T00:00:00+00:00"
export GIT_COMMITTER_DATE="2026-08-03T00:00:00+00:00"

# emit_arm <number> <slug> <default: false|true>
#
# ONE code path for both arms. Everything except the two parameters is shared, so
# the arms cannot drift apart (REVIEW.md R7-32).
emit_arm() {
  local num="$1" slug="$2" default="$3"
  local msg="$TPL/$num-$slug.msg"
  [ -f "$msg" ] || die "missing commit-message template: $msg"

  git -C "$SRC" am --abort >/dev/null 2>&1 || true
  git -C "$SRC" checkout -q --detach "$MESA_COMMIT"
  git -C "$SRC" reset -q --hard "$MESA_COMMIT"
  git -C "$SRC" clean -qxdf

  git -C "$SRC" apply "$MR_FILE" \
    || die "upstream MR !39751 no longer applies to $MESA_COMMIT" \
           "Either the pin moved or the MR was revised. Do not force it."

  "$PY" "$SCRIPTS_DIR/insert_kgsl_gate.py" \
        --file "$SRC/$KGSL" --default "$default" \
    || die "could not insert the thorip gate for arm $num"

  git -C "$SRC" add -A
  git -C "$SRC" commit -q -F "$msg"
  git -C "$SRC" format-patch -1 --full-index --no-signature --no-numbered \
      --keep-subject --start-number "${num#0}" --stdout \
      > "$PATCHES_DIR/$num-$slug.patch"
  git -C "$SRC" reset -q --hard "$MESA_COMMIT"
  git -C "$SRC" clean -qxdf
  ok "emitted patches/$num-$slug.patch (default=$default)"
}

log "regenerating the paired KGSL arms from one code path"
emit_arm 0201 kgsl-timeline-sync-mr39751  false
emit_arm 0203 kgsl-timeline-sync-enabled  true

# The invariant this script exists to guarantee, asserted immediately rather than
# left for the test suite to discover later.
log "verifying the pair invariant"
"$PY" "$TESTS_DIR/check_paired_arms.py" \
      "$PATCHES_DIR/0201-kgsl-timeline-sync-mr39751.patch" \
      "$PATCHES_DIR/0203-kgsl-timeline-sync-enabled.patch" \
  || die "the two arms diverge beyond the documented default token" \
         "This should be impossible from this script; if it happens, the gate" \
         "insertion or a template has introduced a non-comment difference."

ok "done - both arms regenerated and the pair invariant holds"
