# A/B result - arm 0104

Patch      : 0104-eden-driconf-allow-concurrent-binning.patch
Group      : binning
Mesa pin   : 26.2.0-rc3 @ 5db7111ffb9f932815baf7b299cd4db772e6d301
Arm A zip  : (paste filename + MANIFEST sha256 from out/baseline/)
Arm B zip  : (paste filename + MANIFEST sha256 from out/*0104*/)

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

| Metric | A (baseline) | B (arm 0104) | A again |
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

This arm selects between rendering paths that are both conformant, so pixel
output is expected to be identical. A spot check is still worth doing: capture
2-3 positions in each arm and confirm they match. Report anything that differs
as a bug, not as a tuning result.

## 5. Where this goes

Paste the completed table into docs/TUNING.md under backlog item for arm 0104,
together with the MANIFEST sha256 of both builds and the raw frametime logs.
Absence of results is recorded as "unmeasured" - never as "expected to help"
(PLAN sec.6.6).
