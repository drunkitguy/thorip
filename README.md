# thorip

An A/B testing kit for tuning **Mesa Turnip** on the **Adreno 740** (Snapdragon 8 Gen 2),
targeting the **AYN Thor Pro** running the **Eden** Switch emulator.

---

## ⚠️ Read this before you download anything

**This is not a faster driver. Do not install it expecting better performance.**

- ❌ **Nothing in this repository has ever been compiled, linked, loaded, or run.** Not once.
  There are no binaries and no releases, because nothing has been built.
- ❌ **No performance claim here is proven.** Zero measurements exist. Every optimization is a
  *labelled hypothesis* with a test procedure attached — not a result.
- ❌ **Built with default settings, this produces output bit-identical to upstream Mesa.**
  `patches/series` is intentionally empty. By default, thorip changes nothing.
- ❌ **Two arms contain never-compiled C** (`0201`, `0203`). They may not build. They carry
  ~46 KB of an upstream merge request against a tree whose files have moved since it was written.
- ⚠️ **The Eden match keys are unverified guesses.** Until arm `0101` is run on real hardware,
  a "no difference" result is *ambiguous*, not negative — it cannot be distinguished from
  "the profile never matched Eden at all."

If you came here looking for a Turnip build to flash, you want one of these instead — they are
real, maintained, tested driver distributions and this is not:

- [MrPurple666/purple-turnip](https://github.com/MrPurple666/purple-turnip)
- [K11MCH1/AdrenoToolsDrivers](https://github.com/K11MCH1/AdrenoToolsDrivers)
- [The412Banner/Banners-Turnip](https://github.com/The412Banner/Banners-Turnip)

---

## What this actually is

A reproducible harness for answering one question with evidence instead of guesswork:

> Do Turnip's existing tuning knobs want different values on an Adreno 740 running a Switch
> emulator than the defaults upstream chose for desktop games via DXVK?

The most useful finding so far is a **negative** one. Several planned optimizations dissolved on
contact with the real Mesa source, because upstream already does them:

| Planned | Reality |
|---|---|
| Flip the Android disk shader cache | Override already works via `os_get_option()`; needs root/ADB, so it's power-user documentation, not a deliverable |
| Bound autotune `ZPASS_DONE` overhead | Upstream already skips instrumentation below 5 draws (`tu_autotune.cc`) |
| Write a concurrent-binning heuristic | Already a driconf key: `tu_allow_concurrent_binning` |
| Write an LRZ heuristic | Already a driconf key: `disable_conservative_lrz` |

What survived is genuinely a *measurement* problem, not a coding one. Hence: a testing kit.

## Contents

| Path | What |
|---|---|
| `patches/` | 10 arms — 7 driconf data (`01xx`), 3 source (`02xx`). All apply to the pinned SHA with every pre-image blob asserted. |
| `scripts/` | One-command build, packaging, ELF/package validation, A/B helper, Windows entry point, digest-pinned Dockerfile, two deterministic generators. |
| `config/` | Pinned baseline, Eden driconf profile, meson cross file, `meta.json` template. |
| `tests/` | 106 offline checks. Run on Windows with no toolchain. Mutate nothing. |
| `docs/` | `PLAN.md` (backlog + rationale), `TUNING.md` (per-arm measurement procedure), `REVIEW.md` (8 adversarial review rounds), `INSTALL.md`, `STATUS.md`. |

**Pin:** `mesa-26.2.0-rc3` @ `5db7111ffb9f932815baf7b299cd4db772e6d301`

Pinned to 26.2 rather than the newer 26.1.x on purpose: `00-turnip-defaults.conf` and
`tu_drirc_gen.py` do not exist before the 26.2 drirc split, and every driconf arm depends on them.

## Running the offline checks

No toolchain required:

```bash
python tests/run_tests.py
```

## Building (Linux/WSL + Android NDK)

Reproduce upstream first — a fork that can't reproduce its baseline is worthless:

```bash
bash scripts/build.sh --baseline
```

Then build a single arm. Only one arm at a time; all arms insert at the same anchor and conflict
textually, so the build refuses a second `--with=`:

```bash
bash scripts/build.sh --with=0201
```

The build refuses to proceed on an unset pin, a version mismatch, a changed upstream blob, a patch
that doesn't apply, a non-aarch64 ELF, or a `meta.json` disagreeing with the real soname.

## If you have an AYN Thor Pro

You are the missing ingredient. Everything here is a harness for an experiment nobody has run.

1. Build and install arm `0101` (the probe). It reports which driconf match key reaches Eden by
   renaming the GPU string. **Never ship a `0101` build to anyone, and produce no performance
   numbers from it** — it renames the device for every Vulkan app and Eden may key its own
   workarounds on GPU name, which would confound any measurement.
2. Report what the GPU name says. That single result tells us whether any other arm can be
   interpreted at all.
3. Then follow `docs/TUNING.md` §3 — 10+ minute runs, p99/p99.9 frametimes, first-minute vs
   last-minute comparison. **Sustained, not average.** On a 6000 mAh handheld a change that raises
   peak FPS while raising power is a regression.

## Honesty rules this repo enforces on itself

The test suite fails the build on fabricated performance claims. Predicted *direction* is allowed
inside an explicit `HYPOTHESIS (unmeasured)` block; predicted *magnitude* never is, and
indicative-mood phrasing like "reduces stutter" counts as fabrication. See `tests/run_tests.py`.

Reviewed adversarially across 8 rounds: 2 BLOCKING and 7 MAJOR findings raised and closed
(`docs/REVIEW.md`). That sign-off certifies artifact quality and honesty — real diffs against a
verified pin, real option and symbol names, working kill-switches, no invented numbers. **It does
not certify that the driver builds, renders correctly, or is faster.**

## Licence and attribution

MIT — see [`LICENSE`](LICENSE). Patches are derivative works of Mesa.

Arms `0201`/`0203` redistribute upstream Mesa merge request **!39751**, which is **not this
project's work**. See [`ATTRIBUTION.md`](ATTRIBUTION.md).
