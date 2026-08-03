# INSTALL — building and installing thorip

Owner: **coder**. Companion document: `docs/TUNING.md` (how to A/B a knob).

> **Read this first.** thorip has never been compiled and never been run. There
> is no AYN Thor Pro on this project and no meson, ninja, NDK or clang on the
> machine it was written on (`PROJECT_BRIEF.md` §4). What follows is a pipeline
> that should produce a driver, and a procedure for finding out whether it does.
> Nothing here claims thorip is faster than upstream Turnip. No such measurement
> exists.
>
> The default build applies **zero patches** and is therefore upstream Turnip
> behaviour by construction (see `patches/series` for why). Every candidate
> change is an opt-in arm you build separately.

---

## 1. What you get

Artifacts are written **outside the repo**, because `PROJECT_BRIEF.md` §7
sanctions only six directories in the repo root. The default location is a
sibling directory next to the repo (`../thorip-out/<label>/`); override with
`THORIP_OUT`, `--out=`, or `-OutDir` on Windows. **Every build prints the
absolute path at the end**, so you never have to guess.

| Artifact | Path | What it is |
|---|---|---|
| Driver | `<out>/<label>/libvulkan_freedreno.so` | arm64-v8a Turnip build |
| Package | `<out>/<label>/thorip-<ver>-<label>-<date>-<sha>.adpkg.zip` | what you load in Eden |
| Manifest | `<out>/<label>/MANIFEST.txt` | pinned SHA, toolchain, meson flags, sha256 |

The soname stays `libvulkan_freedreno.so`. It is never renamed: AdrenoTools
resolves the driver by that exact name, so a "thorip" soname would simply fail
to load. Fork identity lives in `meta.json` and the zip filename only.

---

## 2. Build

### 2.1 Windows (the expected host)

```powershell
# Validate the repo without building anything. Pure Python, no container.
.\scripts\thorip.ps1 -Tests

# Build. Uses Docker if present, otherwise WSL2.
.\scripts\thorip.ps1

# Build an A/B arm instead of the default.
.\scripts\thorip.ps1 --with=0101
```

`thorip.ps1` does not compile anything itself; it forwards to `scripts/build.sh`
inside Docker or WSL2, because cross-compiling Turnip needs a Linux userspace.
The first run downloads the pinned Android NDK (about 747 MiB) into a named
Docker volume, so later runs reuse it.

### 2.2 Linux, WSL2, or inside the container

```bash
scripts/build.sh --help          # all options
scripts/build.sh --baseline      # zero patches (PLAN T0.3 reference build)
scripts/build.sh --with=0104     # opt-in arm 0104
scripts/build.sh --only=0105     # only patch 0105, ignoring patches/series
scripts/build.sh --verify-patches  # apply + validate, skip the compile
```

Reproducible container build:

```bash
docker build -f scripts/Dockerfile -t thorip:pinned scripts/
docker run --rm -v "$PWD":/repo -v thorip-work:/thorip-work \
           -e THORIP_WORK=/thorip-work -w /repo thorip:pinned scripts/build.sh
```

The base image is pinned by digest and meson/ninja/mako by exact version, so two
runs of the same commit should produce the same toolchain.
`tests/test_pins.py` fails if `scripts/Dockerfile` and `config/BASELINE.env` ever
disagree about those versions.

### 2.3 What the build refuses to do

The pipeline is deliberately brittle in the places where silence would be worse
than failure. It aborts, with an actionable message, if:

- any pin in `config/BASELINE.env` is empty (it never falls back to "latest");
- `MESA_COMMIT` is not a full 40-character SHA;
- the checked-out tree's `VERSION` disagrees with `MESA_VERSION`;
- the blob hash of `src/freedreno/vulkan/00-turnip-defaults.conf` has changed
  upstream (every patch edits that file, so a reshuffle must be a loud failure
  and not a rejected hunk later);
- **any patch fails to apply.** There is no `|| true` on patch application
  anywhere, and `tests/run_tests.py` asserts that there never will be;
- the patched driconf XML is malformed or uses an option Turnip does not declare;
- the built `.so` is not aarch64, or its `DT_SONAME` does not equal
  `libvulkan_freedreno.so`, or it does not export `vk_icdGetInstanceProcAddr`;
- `meta.json` `libraryName` disagrees with the real soname, or `minApi`
  disagrees with the API level the library was compiled against.

### 2.4 Reproducibility (PLAN T0.4)

Run `scripts/build.sh --baseline` twice in a clean container and compare the
`sha256` in each `MANIFEST.txt`. **This has not been done.** If the two differ,
the difference must be explained (build-id or timestamp embedding are the usual
causes) and recorded before any driver change is evaluated — otherwise you cannot
tell a real delta from build noise.

---

## 3. Install into Eden (AdrenoTools)

thorip is loaded at runtime by the emulator. It is **not** a system driver, needs
no root, and does not touch `/vendor`. Nothing about this procedure is
thorip-specific; it is the standard AdrenoTools custom-driver flow.

1. Copy `thorip-*.adpkg.zip` to the device (USB, or `adb push`).
2. Open **Eden**.
3. Go to the graphics/driver settings and find the custom GPU driver picker.
   In yuzu-derived emulators this is **Settings → Graphics → GPU driver →
   Install** (the exact wording varies by Eden build).
4. Select the `.adpkg.zip`. Eden lists installed drivers using fields from
   `meta.json`. **Which fields it surfaces is unverified**, so thorip encodes the
   patch arm in `name` *and* `packageVersion` *and* `description` rather than
   betting on one of them: `thorip-baseline` and `thorip-0104` are
   distinguishable whichever field the picker shows. `MANIFEST.txt`'s sha256
   remains the authoritative identity — `26.2.0-rc3-baseline-...` and `26.2.0-rc3-0104-...` are
   distinguishable at a glance.
5. Select the newly installed driver so it becomes active.
6. Fully close and reopen Eden. Do not trust a driver switch without a restart.
7. Confirm it actually loaded before drawing any conclusion — see §4.

### 3.1 Which build to install for which purpose

| Goal | Build |
|---|---|
| Reference for every later comparison | `--baseline` |
| Find out whether the Eden driconf profile matches at all | `--with=0101` |
| GMEM vs sysmem sweep | `--with=0102`, then `--with=0103` |
| Concurrent binning | `--with=0104` |
| LRZ retention (visual risk — read `docs/TUNING.md` first) | `--with=0105` |
| Concurrent binning **and** LRZ together (inherits 0105's visual gate) | `--with=0106` |

Only ONE arm can be applied per build, regardless of group. That is enforced, not
advisory: every arm inserts at the same point in the same file, so any two
conflict textually. `build.sh` refuses a second `--with=` before it even checks
for a toolchain. Verified for all 20 ordered pairs of the five original arms.

To test concurrent binning together with non-conservative LRZ, use the dedicated
combined arm `--with=0106`; it cannot be built by stacking 0104 and 0105.

---

## 4. Smoke test before measuring anything

Do this every time you switch drivers. A measurement taken against a driver that
silently failed to load is worse than no measurement.

1. **Eden reports the driver.** Open Eden's driver/GPU information and confirm it
   names Turnip and an Adreno 740. On this device the a740 is identified by
   `chip_id = 0x43050a01` (`src/freedreno/common/freedreno_devices.py`, the
   `GPUId(chip_id=0x43050a01, name="FD740")` entry, annotated "KGSL, no speedbin
   data" — which also confirms this part is driven through KGSL, not DRM/MSM).
2. **The package identity matches what you meant to install.** Compare the
   version string Eden shows against the `packageVersion` in that build's
   `MANIFEST.txt`.
3. **TOTK boots to actual gameplay**, not just to a title screen.
4. **No new visual corruption** versus a known-good third-party Turnip build of a
   similar Mesa version (a Banners-Turnip or whitebelyash build is a reasonable
   control). Check at least: a foliage-heavy outdoor scene, a water surface, a
   shrine interior, and the UI overlay.
5. **Play for 10 minutes without a crash, hang or device-lost event.**
6. Record the Eden settings snapshot and a 10-minute frametime log. That log
   becomes the baseline every later A/B compares against (PLAN T0.5).

The full step-by-step version of this is `tests/on-device-smoke.md`.

If any step fails, stop. Do not proceed to tuning and do not report numbers.

---

## 5. Rollback and recovery

thorip cannot brick the device. It is an unprivileged shared library loaded by
one app, so the worst realistic outcomes are that Eden crashes on launch, renders
incorrectly, or triggers a GPU reset that Android recovers from.

**To roll back, in increasing order of severity:**

1. **Switch drivers in Eden.** In the GPU driver picker, select the system
   driver (usually listed as "Default" or "System") instead of thorip, then
   restart Eden. This is the normal fix and resolves essentially every case.
2. **Uninstall the thorip package** from the same picker.
3. **Clear Eden's shader/pipeline caches.** Eden generally invalidates its own
   cache when the driver changes, but if you see corruption that persists across
   a driver switch, clear it explicitly from Eden's settings.
4. **Delete the Mesa on-disk shader cache**, if and only if you enabled it per
   `docs/TUNING.md` §5. It is off by default. Its location is whatever you set
   `mesa.shader.cache.dir` to; delete that directory. A stale or corrupt shader
   cache can produce a crash or a wrong shader, and it survives a driver switch,
   which makes it the one piece of persistent state worth suspecting.
5. **Clear Eden's app data**, or reinstall Eden. This loses Eden settings.

**If Eden will not start at all with thorip selected:** clear Eden's app data
(Android Settings → Apps → Eden → Storage → Clear data). That resets the driver
selection back to the system driver.

**Report a rollback as a result.** "Arm 0105 rendered the Depths incorrectly and
was rolled back" is a genuine, valuable finding and belongs in `docs/TUNING.md`.

---

## 6. Known gaps, stated plainly

- **Not compiled.** No build of this repo has ever been run. `meson setup` may
  fail on a flag combination nobody has exercised.
- **NDK hash not pinned.** `NDK_SHA256` in `config/BASELINE.env` is empty
  because nobody here downloaded the archive. The build enforces the archive's
  byte length and its self-reported `Pkg.Revision`, warns loudly, and prints the
  computed hash. The first person to build should paste that hash into
  `BASELINE.env` and commit it.
- **Pinned to a release candidate.** `mesa-26.2.0-rc3`. Immutable and
  reproducible because it is pinned by SHA, but less field-tested than a final
  release. `26.1.x` was rejected for a concrete reason recorded in
  `config/BASELINE.env`.
- **Eden's driconf match key is unverified.** Whether any per-app profile
  reaches the driver inside Eden is exactly what arm 0101 exists to determine.
  Until it reports, a null result from any other arm is ambiguous: it could mean
  "no effect" or "never matched".
- **Zero performance data.** Every entry in `docs/TUNING.md` is marked
  unmeasured, and will stay that way until a device owner fills it in.
