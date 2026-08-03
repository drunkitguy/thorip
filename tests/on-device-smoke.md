# On-device smoke procedure

The rest of `tests/` runs without hardware. This file is the part that cannot:
the minimum a human with an AYN Thor Pro must do **before any measurement is
worth recording**. Run it after every driver switch, including switching back to
the baseline.

A measurement taken against a driver that silently failed to load is worse than
no measurement, because it looks like data.

Estimated time: about 20 minutes.

---

## S0 — Preconditions

- [ ] Battery at 80% or above, **charger unplugged**
- [ ] Device rested to ambient temperature
- [ ] Airplane mode on, no other apps running
- [ ] Screen brightness at a fixed, recorded value
- [ ] The `.adpkg.zip` to test, and its `MANIFEST.txt`, are both to hand

Record the `MANIFEST.txt` `sha256` now. Every later claim must cite it.

---

## S1 — Install and select

- [ ] Install the `.adpkg.zip` in Eden's GPU driver picker
- [ ] Select it
- [ ] **Fully close and reopen Eden** — never trust a driver switch without a restart

**Result:** pass / fail. If Eden refuses the package, stop and record the exact
error. A rejected package usually means a `meta.json` or ABI problem, which is a
build bug, not a device problem.

---

## S2 — Identity

- [ ] Eden's driver/GPU info names **Turnip** and an **Adreno 740**
- [ ] The version string Eden shows matches the `packageVersion` in `MANIFEST.txt`

The a740 on this device reports `chip_id = 0x43050a01`
(`src/freedreno/common/freedreno_devices.py`, annotated "KGSL, no speedbin
data" — which also confirms the KGSL path rather than DRM/MSM).

**This step is what catches "the driver did not actually load".** If Eden shows
the system driver's identity instead, everything after this is meaningless.

**Result:** pass / fail. Record the exact strings Eden displays.

> Building arm 0101? Then the GPU name is *expected* to be a
> `thorip-probe-...` marker. Record which one and look it up in
> `docs/TUNING.md` §4.2 — that is the whole point of that arm.

---

## S3 — Boot to gameplay

- [ ] TOTK reaches **actual gameplay**, not just the title screen
- [ ] Load the fixed save file used by the measurement route

**Result:** pass / fail. Record any error dialog verbatim.

---

## S4 — Visual sanity

Four positions, compared against a known-good third-party Turnip build of a
similar Mesa version (a Banners-Turnip or whitebelyash build is a reasonable
control). This is a coarse check, not the eight-position set — that one is in
`docs/TUNING.md` §3.6 and is mandatory for arm 0105.

- [ ] A foliage-heavy outdoor scene — no flickering, no missing geometry
- [ ] A water surface — no black or rainbow artefacts
- [ ] A shrine interior (heavy blending) — no punched-through walls
- [ ] The UI/menu overlay — text and icons render correctly

**Result:** pass / fail per position. Screenshot anything that looks wrong, even
if you are unsure. "Looks slightly off" is worth recording.

---

## S5 — Stability

- [ ] 10 minutes of continuous play with no crash, no hang, no device-lost event,
      no black screen

Watch specifically for: Eden closing itself, the screen freezing while audio
continues (a GPU hang), and a momentary black flash with a recovered frame (a GPU
reset).

**Result:** pass / fail. Record the count of each event type, not just yes/no.

---

## S6 — Baseline log

Only for the `--baseline` build, and only once per Eden/TOTK version combination.

- [ ] Record the full Eden settings snapshot (see `docs/TUNING.md` §3.1)
- [ ] Capture a 10-minute frametime log along the fixed route
- [ ] Store it next to the `MANIFEST.txt` sha256 it was measured against

That log is the reference every later A/B compares against (PLAN T0.5). Without
it there is no baseline and no comparison is possible.

---

## Verdict

| Step | Result |
|---|---|
| S1 install and select | |
| S2 identity | |
| S3 boot to gameplay | |
| S4 visual sanity | |
| S5 stability | |
| S6 baseline log (baseline build only) | |

**Any failure means stop.** Do not proceed to the A/B protocol and do not report
performance numbers from a build that failed a smoke step. A failed smoke test is
itself a valuable result: record it in `docs/TUNING.md` under the arm it applies
to, with the `MANIFEST.txt` sha256.

If S1–S5 all pass, proceed to `docs/TUNING.md` §3.
