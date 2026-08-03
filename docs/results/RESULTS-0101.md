# A/B result - arm 0101

Patch      : 0101-eden-driconf-probe-match-key.patch
Group      : probe
Mesa pin   : 26.2.0-rc3 @ 5db7111ffb9f932815baf7b299cd4db772e6d301
Arm A zip  : (paste filename + MANIFEST sha256 from out/baseline/)
Arm B zip  : (paste filename + MANIFEST sha256 from out/*0101*/)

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

| Metric | A (baseline) | B (arm 0101) | A again |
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

## 5. Where this goes

Paste the completed table into docs/TUNING.md under backlog item for arm 0101,
together with the MANIFEST sha256 of both builds and the raw frametime logs.
Absence of results is recorded as "unmeasured" - never as "expected to help"
(PLAN sec.6.6).
