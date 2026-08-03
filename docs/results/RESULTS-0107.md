# A/B result - arm 0107

Patch      : 0107-eden-driconf-probe-executable.patch
Group      : probe
Mesa pin   : 26.2.0-rc3 @ 5db7111ffb9f932815baf7b299cd4db772e6d301
Arm A zip  : (paste filename + MANIFEST sha256 from out/baseline/)
Arm B zip  : (paste filename + MANIFEST sha256 from out/*0107*/)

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

| Metric | A (baseline) | B (arm 0107) | A again |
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

## 5. Where this goes

Paste the completed table into docs/TUNING.md under backlog item for arm 0107,
together with the MANIFEST sha256 of both builds and the raw frametime logs.
Absence of results is recorded as "unmeasured" - never as "expected to help"
(PLAN sec.6.6).
