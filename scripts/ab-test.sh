#!/usr/bin/env bash
#
# thorip - A/B run helper. Prints the PLAN sec.6 checklist for one arm, builds the
# paired .adpkg.zip files, and creates a results skeleton for the tester to fill
# in. It CANNOT measure anything: there is no device here.
#
#   scripts/ab-test.sh --arm=0104              build A and B, print the protocol
#   scripts/ab-test.sh --arm=0105 --no-build   just print the protocol
#
set -euo pipefail

# shellcheck source=lib/common.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

ARM=""; DO_BUILD=1
for arg in "$@"; do
  case "$arg" in
    --arm=*)    ARM="${arg#*=}" ;;
    --no-build) DO_BUILD=0 ;;
    -h|--help)  sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $arg" ;;
  esac
done
[ -n "$ARM" ] || die "--arm=NNNN is required" \
    "Available arms:" "$(read_arms | sed 's/^/         /')"

load_baseline
assert_series_files
PATCH="$(resolve_patch "$ARM")"
GROUP="$(arm_group "$ARM" || echo "(none)")"

# The results template is the one artifact that will eventually hold real
# measured data, so it must NOT live in the build-output tree: build.sh does
# `rm -rf` per label there and --out= can redirect it away entirely
# (REVIEW.md R1-21). docs/results/ is inside the repo and durable.
RESULTS="$REPO_ROOT/docs/results"
mkdir -p "$RESULTS"

if [ "$DO_BUILD" = 1 ]; then
  log "building arm A (baseline, zero patches)"
  "$SCRIPTS_DIR/build.sh" --baseline
  log "building arm B (--with=$ARM)"
  "$SCRIPTS_DIR/build.sh" --with="$ARM"
fi

TEMPLATE="$RESULTS/RESULTS-$ARM.md"
cat > "$TEMPLATE" <<EOF
# A/B result - arm $ARM

Patch      : $PATCH
Group      : $GROUP
Mesa pin   : $MESA_VERSION @ $MESA_COMMIT
Arm A zip  : (paste filename + MANIFEST sha256 from out/baseline/)
Arm B zip  : (paste filename + MANIFEST sha256 from out/*$ARM*/)

Every number below must be MEASURED on an AYN Thor Pro. Leave a cell blank if
you did not measure it. Do not estimate, interpolate or copy from another run.
An empty table is a valid, honest result; a guessed table is not.

## 1. Fixed conditions (PLAN sec.6.1) - record ALL of these

| Item | Value |
|---|---|
| Device model / build number | |
| Android version | |
| Eden version | |
| Eden renderer / resolution scale | |
| Eden async GPU / async presentation | |
| Eden pipeline worker count / frame limiter | |
| TOTK version + update/DLC state | |
| Screen brightness (fixed) | |
| Airplane mode on? | |
| Other apps running? | |
| Start battery % (must be >= 80) | |
| Charger unplugged? (must be yes) | |
| Ambient temperature | |
| Device rested to ambient before run? | |

## 2. Route (PLAN sec.6.2)

Write the deterministic 10-minute route here, step by step, once, and then never
change it. A route that cannot be repeated within a few percent is not a route.
Do one throwaway run first to learn it.

    1.
    2.
    3.

## 3. Runs - A, then B, then A again (PLAN sec.6.3)

Discard the first 3 minutes of every run. Between runs: close Eden and let the
device cool to within 2 degrees C of its pre-run temperature.

| Metric | A (baseline) | B (arm $ARM) | A again |
|---|---|---|---|
| p99 frametime (ms) | | | |
| p99.9 frametime (ms) | | | |
| Mean frametime, FIRST minute after warm-up (ms) | | | |
| Mean frametime, LAST minute (ms) | | | |
| Sustained delta (last minus first, ms) | | | |
| Frametime std dev (ms) | | | |
| Count of frames > 25 ms | | | |
| Battery % consumed | | | |
| Start / end skin temperature (degrees C) | | | |
| Crash / hang / device-lost events | | | |

### Verdict rules (do not soften these)

* Arm B is promising ONLY if it wins on **p99 frametime AND the sustained
  last-minute figure**, and does not lose on battery % consumed.
* A win in the first minute with a loss in the last minute is a **REGRESSION**,
  not a win (PLAN sec.4 rule 1).
* If A and A-again disagree materially, the whole test is void: the route or the
  thermal state was not controlled. Redo it.
* Sample size is one device and one tester unless stated otherwise. Say so in
  any claim made from this table (PLAN risk 12).

Verdict: ______________________  (promising / no measurable difference / regression / void)

## 4. Visual-correctness check

EOF

# Arm 0105 changes LRZ behaviour, and 0101 changes a reported string. Only the
# former can corrupt pixels, so only it gets the mandatory screenshot gate.
case "$ARM" in
  0105|0106)
    cat >> "$TEMPLATE" <<'EOF'
MANDATORY for this arm (PLAN sec.6.5). Upstream's own comment says that not
invalidating LRZ on blend + depth-write draws "can lead to incorrect
rendering". Capture all 8 positions in BOTH arms at identical camera positions.
ANY visible difference REJECTS the arm regardless of frametime.

| # | Position | A screenshot | B screenshot | Identical? |
|---|---|---|---|---|
| 1 | dense foliage | | | |
| 2 | water surface | | | |
| 3 | shrine interior (heavy blending) | | | |
| 4 | fire / particle effect | | | |
| 5 | menu / UI overlay | | | |
| 6 | the Depths (dark, heavy overdraw) | | | |
| 7 | sky / cloud view | | | |
| 8 | scene with visible shadows | | | |

Also required before this arm may be recommended at all: evidence that the stock
arm actually LOSES performance to conservative LRZ. Upstream sets both
preconditions; meeting only one is not enough.
EOF
    ;;
  0101)
    cat >> "$TEMPLATE" <<'EOF'
Not applicable as a corruption check: this arm only changes the reported
deviceName. What to record instead is the marker string Eden displays, and what
it means:

REMOVE THIS BUILD once you have read the result. It contains a control section
matching ".*", so it renames the reported GPU for EVERY Vulkan app on the device
that loads this driver, not just Eden. It is a diagnostic, never a shipping build.

NO FRAMETIME LOG FROM THIS BUILD IS ADMISSIBLE. Eden may key its own
workarounds on the reported GPU name, so a renamed device can change emulator
behaviour and confound the very number being measured. Leave section 3 of this
template EMPTY for arm 0101 and measure on a build that does not contain it.

| Reported GPU name | Conclusion |
|---|---|
| thorip-probe-ENGINE-eden | pEngineName matched /[Ee]den/ |
| thorip-probe-ENGINE-yuzu | pEngineName matched /[Yy]uzu/ |
| thorip-probe-APPNAME-eden | pApplicationName matched /[Ee]den/ |
| thorip-probe-APPNAME-yuzu | pApplicationName matched /[Yy]uzu/ |
| thorip-probe-CONTROL-only | driconf WORKS but no regex matched Eden's strings |
| unchanged (e.g. "Adreno (TM) 740") | static driconf is not applying AT ALL |

The last two rows look identical without the control and mean opposite things,
which is exactly why the control section exists. See docs/TUNING.md sec.4.2.

Sections apply in file order and the last match wins, so a specific marker
overrides the control.

This arm carries NO added crash risk: it matches only on applicationName and
engineName, both NULL-normalised upstream. If, and only if, the result is
CONTROL-only, follow up with arm 0107, which probes executable= matching and is
the one arm with a crash-on-launch path.

This probe GATES arms 0102-0106, not just B1. Until it reports, a null result
from any of them must be logged "ambiguous", never "no effect".

Observed name: ______________________
EOF
    ;;
  0107)
    cat >> "$TEMPLATE" <<'EOF'
NO FRAMETIME LOG FROM THIS BUILD IS ADMISSIBLE, same as 0101.

PREREQUISITE: run arm 0101 first, and run this ONLY if 0101 reported
thorip-probe-CONTROL-only. In every other outcome this arm answers a question you
no longer have, and it is the one arm with a crash-on-launch path.

| Reported GPU name | Conclusion |
|---|---|
| thorip-probe-EXECEXACT | executable= matched the package id exactly - best outcome |
| thorip-probe-EXECREGEX | executable_regexp= matched the process name |
| thorip-probe-EXEC-CONTROL | driconf works, executable matching did NOT match |
| unchanged | static driconf not applying - contradicts 0101, re-run it |
| Eden fails to start Vulkan | execName was NULL. THIS IS THE RESULT, not a bug. |

The last row is a real, reportable outcome: execName is not NULL-normalised
upstream (xmlconfig.c:1356 versus :1352/:1354) and parseAppAttr() calls strcmp()
at :773 and regexec() at :779 on it unguarded. A fault proves execName was NULL,
which answers the question and means executable= must never be used in a
measurement arm.

Mitigation if you want the data anyway after a fault:
  setprop mesa.driconf.executable.override thorip-probe
guarantees execName is non-NULL. That then tests whether executable matching
works given a known execName, not what the real execName is.

Observed name (or "failed to start"): ______________________
EOF
    ;;
  *)
    cat >> "$TEMPLATE" <<'EOF'
This arm selects between rendering paths that are both conformant, so pixel
output is expected to be identical. A spot check is still worth doing: capture
2-3 positions in each arm and confirm they match. Report anything that differs
as a bug, not as a tuning result.
EOF
    ;;
esac

cat >> "$TEMPLATE" <<EOF

## 5. Where this goes

Paste the completed table into docs/TUNING.md under backlog item for arm $ARM,
together with the MANIFEST sha256 of both builds and the raw frametime logs.
Absence of results is recorded as "unmeasured" - never as "expected to help"
(PLAN sec.6.6).
EOF

ok "results template: $TEMPLATE"
log "how to set the knob on the device: see docs/TUNING.md sec.4"
log "reminder: this script measures nothing. Only a Thor Pro owner can fill that table in."
