# PLAN.md — "thorip": Turnip fork for AYN Thor Pro (Adreno 740 / a740 / GEN7)

Owner: **planner**. Authority: subordinate to `docs/PROJECT_BRIEF.md`. No code in this file.
Every number in this document is a **hypothesis with a stated test**, never a measured result.

## 0. Research findings that change the shape of this project

Verified during planning, then **re-verified by the coder against a real checkout of the pinned
tree** (`mesa-26.2.0-rc3`, `5db7111ffb9f932815baf7b299cd4db772e6d301`). Items marked **[coder]** were
read out of that checkout and **supersede** my earlier inference from mirrors and docs.

1. **`MrPurple666/purple-turnip` is not a source fork** — 1 commit, `README.md` only, all prebuilt
   `.adpkg.zip`. Nothing to copy. The source-available references are `whitebelyash/mesa-unified`
   branch `turnip/gen8` plus `whitebelyash/AdrenoToolsDrivers` (`turnip_builder.sh`,
   `patches/39751.diff`), and `The412Banner/Banners-Turnip`, whose A6xx/A7xx builds are **pure
   `mesa/main`, no source patches**. Our model: fork a pinned Mesa, carry a small documented series.
2. **Turnip already has an autotuner** (`tu_autotune.cc`) choosing GMEM vs sysmem per renderpass, with
   `TU_AUTOTUNE_ALGO` = `bandwidth` (default) | `profiled` | `profiled_imm` | `prefer_sysmem` |
   `prefer_gmem` and `TU_AUTOTUNE_FLAGS` = `big_gmem` | `tune_small` | `preempt_optimize`. Do **not**
   write a new tiling heuristic from scratch.
3. **Turnip has its own driconf generator** (`tu_drirc_gen.py`) and per-driver defaults
   (`00-turnip-defaults.conf`) — **[coder] but only from Mesa 26.2 onward; at 26.1.x neither file
   exists** and turnip keys still live in `src/util/00-mesa-defaults.conf`. Hence the 26.2.0-rc3 pin:
   26.1.x would cost the entire B1 deliverable. Keys we care about: `tu_autotune_algorithm`,
   `tu_dont_care_as_load`, **`tu_allow_concurrent_binning`** (default `False`),
   **`disable_conservative_lrz`**, `tu_ignore_frag_depth_direction`, `force_vk_devicename`.
4. **[coder] The on-disk shader cache is off by default on Android but needs NO source patch.**
   `disk_cache_enabled()` in `src/util/disk_cache_os.c` takes its override from
   `debug_get_bool_option("MESA_SHADER_CACHE_DISABLE", disable_by_default)` → `os_get_option()` → the
   property system, and upstream's own comment gives the recipe: `mesa.shader.cache.disable=false` plus
   `mesa.shader.cache.dir=<writable path>`. Keying is already correct too — `tu_device_get_cache_uuid()`
   BLAKE3-hashes build id + chip_id + `uche_trap_base` + compiler options. My earlier conclusion
   "therefore B2 is a source patch" **does not follow**.
5. **[coder] Android property derivation, corrected.** `os_get_android_option()` in
   `src/util/os_misc.c` prepends `mesa.` unless the name already starts with `MESA_`, so `THORIP_FOO`
   becomes **`debug.mesa.thorip.foo`**, not `debug.thorip.foo`. Both intermediate and final names are
   `char[PROP_NAME_MAX]` built with `strlcpy`/`strlcat`, so anything over 31 chars is silently truncated
   and the lookup just fails. Consequence: `tu_allow_concurrent_binning` (32 chars) is **not settable as
   a property at all**; `tu_autotune_algorithm` and `disable_conservative_lrz` only in `mesa.*` form.
6. **[coder] driconf matching is limited, and the profile is compiled in.** `tu_init_dri_options()`
   fills `driConfigFileParseParams` with only driverName / applicationName / applicationVersion /
   engineName / engineVersion — no `execname` member — and `xmlconfig.c` falls back to
   `util_get_process_name()`, which for a zygote-forked app does not yield the package name. So **only
   `application_name_match` and `engine_name_match` are usable**; `executable=`/`executable_regexp=`
   can never match. Separately `use_xmlconfig` is force-disabled for Android in the top-level
   `meson.build`, so the conf is baked into `driconf_static.h` and applied with no filesystem access —
   meaning `~/.drirc` and `DRIRC_CONFIGDIR` are dead and **changing the profile needs a rebuild**.
7. **a740 facts from `freedreno_devices.py`:** `has_lrz_feedback`, `has_lrz_dir_tracking`,
   `has_hw_bin_scaling` all `True`; `num_ccu = 6`, `tile_align_w = 96`, `tile_align_h = 32`,
   `num_vsc_pipes = 32`. a7xx uses **two LRZ buffers (one per depth direction)** with an
   `LRZ_FLIP_BUFFER` event, so a depth-direction change need not kill LRZ.
8. **`EXT_graphics_pipeline_library`, `EXT_pipeline_creation_cache_control`, `KHR_pipeline_library`,
   `EXT_descriptor_buffer` are already `= true`** in `tu_device.cc`. Do not "add" them; whether *Eden*
   uses them is unverified and is a plan task.
9. **On KGSL the `profiled` autotune algorithms may silently degrade** — Mesa 26.1 contains `tu: Disable
   features using performance counter for KGSL` and `tu/autotune: Fail gracefully when CP counters are
   unavailable`; AdrenoTools builds are KGSL. Also **`TU_DEBUG=nocb`/`forcecb` control concurrent
   binning**, which whitebelyash disabled at v26 citing IMR/PC performance.
10. **Real file names** under `src/freedreno/vulkan`: `tu_autotune.cc`, `tu_cmd_buffer.cc`,
    `tu_clear_blit.cc`, `tu_device.cc`, `tu_lrz.cc`, `tu_pass.cc`, `tu_pipeline.cc`, `tu_query_pool.cc`
    (**not** `tu_query.cc`), `tu_shader.cc`, `tu_tile_config.cc`, `tu_knl_kgsl.cc`, `tu_queue.cc`,
    `tu_wsi.cc`, `tu_util.cc`, `tu_drirc_gen.py`, `00-turnip-defaults.conf`. `tu_android.cc` is absent
    from the pinned tree; where gralloc handling lives is unverified.

## 1. Goal & non-goals

**Goal.** Produce a build-ready fork of Mesa's Turnip Vulkan driver, named *thorip*, targeting Adreno
740 (GEN7, Snapdragon 8 Gen 2) and the Eden Switch emulator running TOTK on the AYN Thor Pro.
Deliverables: a pinned upstream baseline, individually revertable patches and opt-in arms, an
a740/Eden driconf profile, a one-command reproducible arm64-v8a build producing a valid AdrenoTools
`.adpkg.zip`, and a measurement protocol a device owner can execute. The claim "thorip beats
upstream" is **not** something this project may assert — it is a hypothesis only device-side A/B
measurement per §6 can confirm or refute. Until such data exists every patch is *plausible*, not
*proven*, and the repo must say so.

**Non-goals.** No new shader compiler backend, tiling/binning heuristic, or NIR pass — upstream's
autotuner and ir3 are far better tested than anything we could produce blind. No chasing peak FPS at
the cost of sustained FPS (§4). We will not target a6xx/a750/a830 as primary paths, rename
`libvulkan_freedreno.so`, fork or patch Eden, or claim conformance-affecting shortcuts as
"optimizations" without flagging the correctness cost. No undocumented "hacks" copied from other
packagers without reading the diff and writing down what it does.

## 2. Baseline establishment (step zero — nothing else starts until this passes)

A fork that cannot reproduce upstream is worthless. Order matters.

- **T0.1 Pin the upstream commit.** **Pinned: `mesa-26.2.0-rc3` @
  `5db7111ffb9f932815baf7b299cd4db772e6d301`** (branch `26.2` tip), in `config/BASELINE.env` with
  `MESA_REMOTE`, `MESA_COMMIT`, `MESA_VERSION`, `MESA_BRANCH`, date and rationale. **Rationale — do not
  "downgrade for stability":** at 26.1.x `00-turnip-defaults.conf` and `tu_drirc_gen.py` do not exist,
  which would delete the entire B1 deliverable (§0.3). Also record the mirror (`sailfishos-mirror/mesa`)
  and assert its blob for that SHA matches. Never `--depth=1` without recording the SHA.
- **T0.2 Pin the toolchain.** Record NDK version (reference: `android-ndk-r29`),
  `platform-sdk-version`, clang triple (`aarch64-linux-android34-clang`), meson and ninja
  versions, and the container base image digest.
- **T0.3 Build unmodified upstream.** `scripts/build.sh --baseline` builds the pinned SHA with **zero**
  patches and emits `out/baseline/libvulkan_freedreno.so` plus a manifest (SHA, toolchain versions,
  meson flags, `sha256`).
- **T0.4 Reproducibility gate.** Two consecutive baseline builds in a clean container must produce the
  same `sha256`, or the difference must be explained and recorded (build-id/timestamp embedding). If
  not reproducible, fix that before touching driver code.
- **T0.5 Baseline sanity on device (user-executed).** Package as `thorip-baseline.adpkg.zip`, load in
  Eden on the Thor Pro, confirm the driver string reports Turnip/a740, TOTK boots to gameplay, and
  there is no new visual corruption vs. a known-good third-party build of a similar Mesa version.
  Record the Eden settings snapshot and a 10-minute frametime log. **That log is the baseline every
  later A/B compares against.**
- **T0.6 Patch discipline — corrected to an "arms" model.** `patches/` uses `NNNN-short-name.patch`.
  **[coder] `patches/series` is deliberately empty**: every patch so far is pure driconf data, so
  "applied but default off" is not a thing — applying it *is* enabling it. Candidates live in
  `patches/series.arms` as opt-in, mutually exclusive arms selected with `scripts/build.sh --with=NNNN`;
  `series` gains an entry only after a §6 A/B justifies it. A patch that does not apply cleanly to the
  pinned SHA is a build failure, not a warning.

**Exit criterion:** T0.4 green and T0.5 reported by a real device owner.

## 3. Ranked optimization backlog

Ranked by (expected benefit ÷ risk). **Revised order after the coder's tree verification:** B1, B6,
B2, B3, B4, B7, B5, B9, B8, B10 — B6 and B7 moved because both turned out to be existing driconf keys
(zero code), and B2 moved down because it needs no patch and is still blocked on the Eden question.
IDs are frozen; `docs/TUNING.md` references them.

Cross-cutting requirements for **every** item:
- Kill switch read via `os_get_option()`/`debug_get_option()`. **Corrected naming (§0.5):** `THORIP_FOO`
  resolves to `debug.mesa.thorip.foo` / `vendor.mesa.thorip.foo` / `mesa.thorip.foo`. Since
  `PROP_NAME_MAX` is 32 and truncation fails silently, the derived tail must be **≤ 19 characters** so
  `vendor.mesa.` + tail still fits; reject longer names at review time. For driconf-only arms there is
  no runtime switch at all (§0.6) — the A/B is **paired builds**.
- Default state stated explicitly and justified; a `docs/TUNING.md` entry with problem / mechanism /
  risk / kill switch / measurement.
- **No measurement arm may set `force_vk_devicename`.** Eden may key its own workarounds on GPU name,
  so a device-name marker would change emulator behaviour and confound the very number being measured.
  Arm identity comes from package metadata (§5.8), never from a driver-reported string. The probe is
  the sole exception, and its builds are perf-inadmissible for exactly this reason.

### B1 — Eden + TOTK driconf application profile
- **Problem.** Nothing upstream is tuned for a Switch emulator's renderpass and pipeline-churn pattern
  on a740. Upstream already concedes engine-specific tuning matters — it ships
  `tu_autotune_algorithm: prefer_sysmem` for DXVK/VKD3D. Eden gets no such entry.
- **Files.** `00-turnip-defaults.conf`, `tu_drirc_gen.py` (only if a new key is needed), mirrored into
  `config/thorip-eden.conf`.
- **Mechanism (corrected).** Add an Eden section using **`application_name_match` or `engine_name_match`
  only** — `executable=`/`executable_regexp=` can never match under Turnip (§0.6) — setting existing
  keys: `tu_autotune_algorithm`, `tu_dont_care_as_load`, and `tu_ignore_frag_depth_direction` /
  `tu_emulate_alpha_to_coverage` only if a specific TOTK bug motivates it.
- **Risk.** Near zero for crashes; a mis-set key can cause a visual regression that is hard to
  attribute because it is invisible in the env. Mitigate by logging the resolved profile at
  `TU_DEBUG=startup`.
- **Kill switch (corrected).** There is none at runtime — `~/.drirc` and `DRIRC_CONFIGDIR` are dead
  on Android and the profile is baked in. The kill switch is **the baseline build**; A/B is paired
  builds (§6.4a). My earlier `THORIP_NO_APP_PROFILE=1` was not implementable and is withdrawn.
- **Measurement.** Paired builds, profile vs. baseline, per §6.
- **Blocking unknown — probe first.** Eden's actual `pApplicationName`/`pEngineName` is unverified
  (`git.eden-emu.dev` is 403 unauthenticated; the GitHub-side Eden Android fork is README-only). Patch
  **0101** sets `force_vk_devicename` to a distinct marker per candidate match key, read off Eden's
  reported GPU name with no root. **Until 0101 reports, a null result from any B1/B6/B7 arm is ambiguous
  between "no effect" and "never matched"** and may not be recorded as the former (risk 7).
- **[coder] The probe's own circularity is closed.** `driconf.dtd` declares
  `<!ELEMENT device (application | engine)*>`, so no option can sit driver-global; but
  `driParseConfigFiles()` normalises a missing name to `""` and matching is unanchored `regexec()`, so
  **`application_name_match=".*"` matches unconditionally** and is a legal stand-in for a global
  default. Placed first (last match wins), it separates the two outcomes that were previously
  indistinguishable: control-marker-only ⇒ driconf works but our regexes miss Eden's strings; unchanged
  device name ⇒ static driconf is not applying at all, B1 collapses and everything re-ranks.
- **Probe builds yield no admissible performance data.** The `.*` control renames the GPU for every
  Vulkan app loading the driver, and Eden may key its own workarounds on GPU name. A 0101 build is for
  reading one string and is then removed; no frametime log from it enters `docs/TUNING.md`.

### B2 — Get the on-disk pipeline/shader cache actually enabled on Android (no patch)
- **Problem.** The cache is off by default on Android, so every launch may re-run ir3 compilation for
  every pipeline. TOTK on Eden creates a very large number of pipelines and creation stalls are the
  dominant *felt* problem in Switch emulation; on a 120 Hz panel a 20 ms compile stall is a visible
  hitch. Avoiding warm-start compiles also cuts CPU work, which helps thermals (§4).
- **Mechanism (corrected — configuration, not code).** Per §0.4 the override is already exposed: set
  properties `mesa.shader.cache.disable=false` and `mesa.shader.cache.dir=<writable path>`, or have the
  emulator `setenv` the equivalents before `adrenotools_open_libvulkan`. Keying already includes the
  build id via `tu_device_get_cache_uuid()`, so **my earlier (a) flip-the-default, (b) derive-the-dir
  and (d) add-build-id-to-key are withdrawn as reinvention.** Ship documentation plus, at most, a size
  cap recommendation.
- **Risk.** Storage growth and first-run I/O only; the keying risk I previously flagged does not apply.
- **Kill switch.** `mesa.shader.cache.disable=true`, plus a documented "delete the cache dir"
  recovery step in `docs/INSTALL.md`.
- **Measurement.** Cold run (cache wiped) vs. warm run on the same 10-minute route: count and total
  duration of frametime spikes > 25 ms, time-to-first-input, and cache dir size.
- **Blocking unknown.** (i) Does Eden already set these? (ii) Does Eden's own pipeline cache make the
  driver-level cache redundant? Both **unverified**; if (ii) is yes, B2 is dropped entirely. Note the
  property path needs root or ADB, so if Eden does not set them itself this item may be
  undeliverable to ordinary users regardless of merit — say that plainly rather than shipping it.

### B3 — a740-specific GMEM vs sysmem (autotune) tuning
- **Problem.** The default `bandwidth` algorithm estimates per-pixel bandwidth with a fixed GMEM
  handicap, falling back on a small draw-call threshold when it has no history. It is not tuned for
  a740's GMEM size and `num_ccu = 6`, nor for an emulator's mix of many small and a few large
  renderpasses. GMEM/binning is the biggest single perf lever on a tiler, and community a7xx builds
  frequently ship **forced sysmem**, suggesting the default decision is not reliably right here.
- **Files.** `tu_autotune.cc`/`.h`, `tu_tile_config.cc`.
- **Mechanism.** Do **not** rewrite the algorithm: (a) make the tunable constants (GMEM handicap
  ratio, no-history draw-call threshold, `big_gmem` threshold, `tune_small` gating) readable from
  env/property so they can be swept on device; (b) add an a740 default set behind a flag once sweep
  data exists; (c) evaluate `TU_AUTOTUNE_FLAGS=big_gmem,tune_small` as a candidate Eden default.
- **Risk.** Medium. Low corruption risk (both modes are correct paths); the real risks are a
  regression on scenes we never tested, and a thermal regression if we bias toward the
  higher-bandwidth mode.
- **Kill switch.** Existing `TU_AUTOTUNE_ALGO`/`TU_AUTOTUNE_FLAGS`; plus `THORIP_AT_TUNE=0` to
  restore upstream constants.
- **Measurement.** §6.3 sweep over `bandwidth`, `profiled`, `prefer_gmem`, `prefer_sysmem`, and
  `bandwidth`+`big_gmem,tune_small`; report sustained FPS, 1% low, and battery drain per arm.
- **Plan task.** Verify whether `profiled`/`profiled_imm` function at all on KGSL on this device
  (CP performance counters may be unavailable). If they do not, say so in `docs/TUNING.md` rather
  than recommending them.

### B4 — Eliminate redundant tile load / store / resolve work
- **Problem.** In GMEM mode each tile pays a load (restore) and a store (resolve). Emulators
  routinely begin renderpasses with `LOAD_OP_LOAD` on attachments whose contents are never read. At
  1080p on unified LPDDR5X, needless tile traffic costs both frametime and power — exactly the work
  that raises SoC temperature and lowers *sustained* FPS.
- **Files.** `tu_pass.cc` (load/store op derivation), `tu_cmd_buffer.cc` (renderpass begin/end, tile
  loop), `tu_clear_blit.cc` (the actual load/store/resolve blits).
- **Mechanism.** (a) First **measure**: `TU_DEBUG=log_skip_gmem_ops` already logs skipped GMEM ops —
  establish how many loads/stores upstream already skips before writing a line of code. (b) Evaluate
  the existing `tu_dont_care_as_load` driconf key rather than reinventing it. (c) A/B
  `TU_DEBUG=noconcurrentresolves`/`noconcurrentunresolves`/`nobinmerging`/`3d_load`. (d) Only if a
  concrete redundant case is proven, add a narrowly scoped skip.
- **Risk.** High if done carelessly: skipping a load that *was* needed produces garbage or stale
  framebuffer content — the classic "flickering / rainbow" artifact class. Any new skip stays opt-in
  until a device owner confirms clean output.
- **Kill switch.** `THORIP_TILE_SKIP=0`, opt-in until validated (name shortened to fit the §3 budget).
- **Measurement.** Skip counts from `log_skip_gmem_ops` before/after; then the §6 A/B, plus an
  explicit **visual check list** (see §6.5) because this is a corruption-prone change.

### B5 — KGSL timeline-based synchronization (upstream MR !39751)
- **Problem.** Turnip's KGSL backend uses syncobj-style submission; a timeline-based path exists as
  upstream MR !39751 and is already carried as `patches/39751.diff` by whitebelyash. Emulators
  submit many small command buffers per frame and synchronize heavily, so per-submit sync overhead
  is CPU work on a device whose CPU is also running JIT recompilation — a plausible
  frametime-variance win.
- **Files.** `tu_knl_kgsl.cc`, `tu_queue.cc`/`.h`, `tu_device.h`, `tu_common.h`,
  `src/vulkan/runtime/vk_semaphore.c`.
- **Mechanism.** Carry the MR as a patch: it adds a `tu_kgsl_sync_impl_type` (`SYNCOBJ`/`TIMELINE`),
  KGSL timeline ioctl wrappers, a timeline sync type, and a submit router that prefers timelines when
  the kernel supports them, with runtime probing at KNL load.
- **Risk.** Medium-high, of the worst kind: sync bugs manifest as hangs, GPU resets, or hard-to-reproduce
  corruption. Depends on kernel support we cannot verify, and as an in-review MR it may be revised.
- **Kill switch.** `THORIP_KGSL_TL=0` forces `SYNCOBJ` (name within the ≤19-char tail budget, §3).
  Opt-in only; promote only after a device owner reports a clean multi-hour session.
- **Measurement.** Frametime std-dev and 1% low over a 10-minute route; device-lost/hang count;
  confirm the selected sync path from a startup log line.

### B6 — Concurrent binning: evaluate the a740 default
- **Problem.** a7xx supports concurrent binning, but it is off by default. It also interacts with LRZ —
  a7xx needs two LRZ buffers partly *because* of CB, and `tu_lrz.cc` issues `FD_LRZ_FLIP` when it is
  dynamically enabled — so getting this wrong costs both bandwidth and LRZ effectiveness.
- **Mechanism (corrected — it is a driconf key, zero code).** **[coder] `tu_drirc_gen.py` declares
  `tu_allow_concurrent_binning`, default `False`**, with the comment that CB is disabled by default
  "because it regresses performance on desktop games". That justification does **not** cover a Switch
  emulator on a740, which is exactly what makes it worth testing. So: an Eden-scoped driconf arm
  setting it `true`, plus the existing `TU_DEBUG=nocb`/`forcecb` for cross-checking.
- **Risk.** Low corruption risk (both are supported paths); one known upstream bug pattern involves
  LRZ with `TU_DEBUG=gmem,forcebin`, so combinations must be tested, not just single flags.
- **Kill switch.** Baseline build (the key is not property-settable — 32 chars, §0.5); plus
  `TU_DEBUG=nocb`/`forcecb` as an independent runtime cross-check.
- **Measurement.** §6 A/B with three arms: upstream default, CB-enabled arm, `TU_DEBUG=forcecb`.

### B7 — Keep LRZ alive more often on a740
- **Problem.** `tu_lrz.cc` disables LRZ for a whole renderpass in many cases (FS writes depth or has
  side effects, depth-write + `ALWAYS`/`NOT_EQUAL`, direction change, blending that reads dest, depth
  `DONT_CARE`, differing depth attachments across subpasses, secondaries without GPU tracking, sysmem
  without `has_lrz_feedback`, stencil writes, depth `vkCmdClearAttachments`). LRZ is early-Z rejection;
  losing it means shading occluded fragments, and TOTK is a heavy-overdraw open world where it pays
  most. a740 has `has_lrz_feedback`, `has_lrz_dir_tracking` and two LRZ buffers, so several historical
  "must disable" reasons are pre-a7xx.
- **Mechanism (corrected — an upstream driconf key covers the main case).** **[coder]
  `disable_conservative_lrz` is declared in `tu_drirc_gen.py`**; its comment says conservative LRZ
  (default on) invalidates LRZ on blend+depth-write draws and that a driconf opt-out is the
  *intended* per-game mechanism. So the hand-written `tu_lrz.cc` change I scoped is **not needed for
  that case** and is withdrawn from Phase 4; only a bespoke a740 device-info gating for a
  provably-pre-a7xx disable condition would still require code, and that stays deferred behind data.
- **Risk. Unchanged — still the highest visual-corruption risk in the backlog.** Upstream itself
  states the opt-out "can lead to incorrect rendering" and sets **two preconditions**: no problematic
  draw sequence in the app, *and* a measured loss attributable to conservative LRZ. **Neither is
  established for TOTK.** A wrongly retained LRZ buffer gives missing or punched-through geometry,
  scene-specific and subtle. Opt-in arm only, with device-owner sign-off on screenshots.
- **Kill switch.** Baseline build; `TU_DEBUG=nolrz` remains the global runtime hammer (upstream
  caveat: toggled at runtime, `nolrz` still allocates LRZ).
- **Measurement.** GPU-bound scene with heavy overdraw (dense forest / Depths). Report sustained
  FPS delta **and** a side-by-side screenshot set at fixed camera positions (§6.5). If any
  screenshot differs, the patch is rejected regardless of FPS.

### B8 — Reduce per-pipeline creation cost (investigate before patching)
- **Problem.** Eden creates a very large number of `VkPipeline` objects. `EXT_graphics_pipeline_library`
  and `EXT_pipeline_creation_cache_control` are already advertised by Turnip, but whether Eden uses
  them, and whether Turnip's GPL fast-link path actually avoids a full relink on a740, is unknown.
  Compile stalls, not steady-state throughput, are what makes TOTK feel bad, and any reduction in
  per-pipeline work compounds with B2.
- **Files.** `tu_pipeline.cc`, `tu_shader.cc`; `IR3_SHADER_DEBUG` knobs (`nouboopt`, `spillall`,
  `nopreamble`, `nofp16`) for measurement only.
- **Mechanism.** Phase 1 is **measurement, not modification**: an opt-in counter of pipeline
  creations, GPL fast-link hits, cache hits/misses and total compile time, dumped at process exit.
  Phase 2, only if the data justifies it: cut redundant ir3 variant compilation or work in the
  fast-link path. Any Phase 2 change must be justified by Phase 1 numbers.
- **Risk.** Medium — compiler-adjacent changes can produce wrong shaders, the worst class of bug.
  Ranked below the boring wins, and Phase 2 may legitimately never happen.
- **Kill switch.** `THORIP_PIPE_STATS=1` (default off); `THORIP_PIPE_FAST=0` for any Phase 2 change.
- **Measurement.** Pipeline count, cumulative compile ms, stall histogram vs. baseline, same route.

### B9 — Autotune sample-counting overhead in renderpass-heavy workloads
- **Problem.** The autotuner writes `ZPASS_DONE` at renderpass begin/end to count samples and
  inserts paired fake events when the app itself uses occlusion queries. With very many small
  renderpasses per frame the profiling overhead may exceed the benefit of the decision, and Switch
  emulators generate far smaller renderpasses than the native apps upstream mostly tunes for.
- **Files.** `tu_autotune.cc`, `tu_query_pool.cc`.
- **Mechanism.** Bound autotune profiling — skip instrumentation for renderpasses below a pixel/draw
  threshold and reuse the cached decision, or cap instrumented renderpasses per frame. Compare
  against `prefer_gmem`/`prefer_sysmem`, which removes profiling entirely and is the zero-code
  baseline for this hypothesis.
- **Risk.** Low corruption risk; the risk is a worse tiling decision, i.e. a perf regression.
- **Kill switch.** `THORIP_AT_PROF=full|bounded|off`, default `full` (upstream).
- **Measurement.** `full` vs `bounded` vs `off` (`prefer_*`) arms in the §6.3 sweep.

### B10 — Present path and pacing on a 120 Hz panel
- **Problem.** Present mode, swapchain image count, and pacing interact with a 120 Hz panel and
  Eden's own frame limiter; a mismatch shows up as judder at otherwise-adequate FPS. TOTK targets
  30 fps internally, so the frame-to-refresh mapping matters more here than at 60 Hz.
- **Files.** `tu_wsi.cc` and the shared `src/vulkan/wsi` layer.
- **Mechanism.** Investigation first: report which present modes and `minImageCount` Turnip advertises
  here, and whether Eden's "Async Vulkan Presentation" changes the requested mode. Change only if a
  concrete mismatch is found — much of the fix may belong in Eden settings rather than the driver,
  and we say so if that is what the evidence shows.
- **Risk.** Low-medium; a wrong image count can increase latency or cause tearing.
- **Kill switch.** `THORIP_PRESENT=0`.
- **Measurement.** Frametime histogram (looking for a bimodal 8.3/16.6 ms pattern) plus a
  subjective judder rating at fixed settings.

## 4. Thermal and sustained-performance policy

On a 6000 mAh handheld with an SM8550 the binding constraint is heat, not peak throughput. The success
metric is therefore **sustained FPS after 20 minutes of continuous play**, not peak or 60-second average.

Rules:
1. **Every A/B run in §6 is a minimum of 10 minutes**, first 3 discarded as warm-up. A change that
   wins in the first minute and loses at minute 15 is a **regression**.
2. **Report power alongside FPS** — battery delta and, where available, battery current and skin/GPU
   temperature at start and end. A change that gains FPS while raising average power is acceptable
   only if sustained FPS also improves.
3. **Bandwidth-reducing changes are preferred over clock-consuming ones.** B4 (less tile traffic) and
   B2 (less CPU compile work) are thermally *positive*; B3 biased toward sysmem is thermally
   *negative* and must clear a higher bar.
4. **No always-on instrumentation.** Counters and logging (B8, B9) are opt-in — instrumentation
   itself burns power.
5. **Never force clocks or priorities as an "optimization."** `TU_DEBUG=hiprio` and similar can make a
   benchmark look better while making sustained play worse; if evaluated at all they go through the
   full thermal protocol and are reported honestly.
6. **Document "sustained" and "burst" profiles** only if the sweep shows they genuinely differ;
   default to sustained.

## 5. Build and packaging pipeline design

`scripts/build.sh` is the one command. It must be runnable in Docker (preferred, deterministic) or
WSL2, because the host is Windows 11 with no meson/ninja/NDK/clang.

Required behaviour:
1. Read `config/BASELINE.env` for the pinned Mesa SHA, NDK version, and SDK level. Fail loudly if
   any is unset — never silently use "latest".
2. Provision the toolchain in the container: Python, meson, ninja, and the pinned Android NDK.
   Record versions into the build manifest.
3. Clone/fetch Mesa at the pinned SHA (mirror fallback recorded in `BASELINE.env`), verify the SHA.
4. Apply `patches/series` in order with `git am --3way`. Support `--baseline` and `--with=NNNN` for
   selecting arms from `patches/series.arms` (T0.6). Any apply failure aborts the build.
5. Generate the meson cross file `config/android-aarch64.txt` for arm64-v8a. Reference shape (from a
   working public builder): `[binaries]` pointing at the NDK's `llvm-ar`,
   `aarch64-linux-android34-clang`, `aarch64-linux-android34-clang++` with `-fno-exceptions
   -fno-unwind-tables -fno-asynchronous-unwind-tables -static-libstdc++`, `ld.lld`, `llvm-strip`;
   `[host_machine]` `system='android'`, `cpu_family='aarch64'`, `cpu='armv8'`, `endian='little'`.
6. Configure meson with, at minimum:
   `-Dbuildtype=release -Dstrip=true -Dplatforms=android -Dplatform-sdk-version=<pinned>`
   `-Dandroid-stub=true -Dgallium-drivers= -Dvulkan-drivers=freedreno -Dfreedreno-kmds=kgsl`
   `-Degl=disabled -Dandroid-libbacktrace=disabled -Dvideo-codecs=`
   Note in the script comments that **`-Dshader-cache-default` cannot re-enable the cache on
   Android** — the override is the property path in §0.4, not a build flag and not a patch.
7. Verify the output: file exists, is `ELF 64-bit LSB shared object, ARM aarch64`, soname is
   `libvulkan_freedreno.so`, and it exports `vk_icdGetInstanceProcAddr`.
8. `scripts/package.sh` produces `thorip-<mesaver>-<date>-<sha>.adpkg.zip` containing exactly
   `libvulkan_freedreno.so` and `meta.json`, whose fields follow the AdrenoTools ADPKG schema:
   required `schemaVersion`, `name`, `author`, `packageVersion`, `vendor`, `driverVersion`, `minApi`;
   optional `description`, `libraryName`. `vendor` = `"Mesa"`, `libraryName` =
   `"libvulkan_freedreno.so"`, `minApi` ≥ 28. **Encode the selected arm into `name`** (e.g.
   `thorip-0104`) **and** into `packageVersion`/`description`. `name` is required, not optional:
   it is the ADPKG human-readable label, whereas whether an emulator's driver picker surfaces
   `packageVersion` is **unverified** — and with paired builds now the primary A/B path (§6.4a), a user
   who cannot tell two installed drivers apart silently invalidates the run. `MANIFEST.txt` sha256
   remains the authoritative identity; `name` only has to be unambiguous to a human mid-test.
9. Emit `out/<build>/MANIFEST.txt`: Mesa SHA, patch/arm list with hashes, toolchain versions, meson
   flags, `.so` sha256. Every reported measurement must cite a manifest.
10. A CI workflow may run the same script, but the script must also work standalone (one fetch of
    Mesa + NDK) so a device owner can rebuild without our CI.

## 6. Measurement protocol (for a Thor Pro owner)

This is the only source of performance truth in the project.

### 6.1 Fixed conditions (record all of these every run)
Device model and build number; Eden version and its full settings snapshot (renderer, resolution
scale, async GPU, async presentation, pipeline worker count, frame limiter); TOTK version and
update/DLC state; driver `.adpkg.zip` filename and its MANIFEST sha256; fixed screen brightness;
airplane mode on; no other apps running; **starting battery ≥ 80%** and charger **unplugged**
(charging changes thermal behaviour); ambient temperature; device rested to ambient before each run.

### 6.2 The route
Define one deterministic 10-minute route from a fixed save file and write it down step by step
(e.g. "load save 'Hyrule Field A'; face north; run 60 s; glide from the tower; enter the shrine;
…"). The same route must be used for every arm of every test, forever — a route that cannot be
repeated within a few percent is not a route. Do a throwaway run first to learn it.

### 6.3 A/B procedure per knob
Run **A** (baseline build) then **B** (arm build) then **A again** to detect drift. Between runs: close
Eden, cool the device to within 2 °C of its pre-run temperature. Discard the first 3 minutes.
Report per run: average FPS (minutes 3–10), **sustained FPS (last 3 minutes)**, 1% low frametime,
frametime std-dev, count of frames > 25 ms, battery % consumed, start/end temperature, and any
crash / hang / device-lost event. A knob is "promising" only if B wins on **sustained FPS and 1% low**,
does not lose on battery, and A-then-A-again agree.

### 6.4 How to set the knobs
Env vars may not reach the driver reliably on Android (zygote fork) and **driconf keys cannot be set at
runtime at all** (§0.6), so paired builds are the *primary* mechanism, not the fallback.
`docs/TUNING.md` documents all three, stating which was verified: (a) **paired `.adpkg.zip` builds**
differing only in the compiled-in arm, via `--with=NNNN` — always works, needs no root, and is the only
path for every driconf arm (B1, B6, B7); (b) Eden's own driver-environment field, if it has one;
(c) Android property, e.g. `setprop debug.mesa.thorip.<tail> 1` — note the corrected `mesa.` infix, the
≤19-char tail budget (§3), and that `tu_allow_concurrent_binning` is unreachable this way. Full derived
name table: `docs/TUNING.md` §4.3.

### 6.5 Visual-correctness check (mandatory for B4 and B7)
At least 8 fixed screenshot positions covering: dense foliage, water surface, a shrine interior (heavy
blending), a fire/particle effect, a menu/UI overlay, the Depths (dark, heavy overdraw), a sky/cloud
view, and visible shadows. Capture the same positions in arms A and B and compare. **Any visible
difference rejects the patch**, regardless of FPS.

### 6.6 Reporting back
One markdown table per knob plus raw frametime logs and the MANIFEST sha256, landing in
`docs/TUNING.md` under the backlog ID. Absence of results is recorded as "unmeasured" — never as
"expected to help", and per risk 7 an unmatched profile is "ambiguous", never "no effect".

## 7. Risk register

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| 1 | **We cannot build or test anything.** No meson/ninja/NDK/clang/Mesa tree, no device. Every patch is unverified and could fail to compile, let alone help. | Fatal to credibility | Ship build-ready, not built. Docker build in §5 so a third party compiles in one command. Every patch defaults **off** unless it is a pure config change. Nothing in the repo may state a performance result. Recruit at least one Thor Pro owner before promoting any default. |
| 2 | Patches don't apply to the pinned SHA, or upstream refactors the touched files | Fork rots immediately | Pin the SHA (§2). Re-verify the series against a new SHA as an explicit task each time we rebase. Keep patches minimal and file-local. |
| 3 | A "win" is actually a correctness bug that only shows in untested scenes (B4, B7 especially) | Corrupted rendering shipped to users | Off by default; mandatory §6.5 screenshot set; reviewer may reject on any visual diff; kill switch documented in `docs/INSTALL.md` with a rollback step. |
| 4 | Sync/timeline change (B5) causes hangs or GPU resets | Device-level instability, data loss risk in-game | Default off; requires a multi-hour clean session report; runtime probe must fall back to syncobj; count device-lost events in every run. |
| 5 | Peak FPS improves, sustained FPS and battery get worse | Fork is worse for actual play | §4 policy: 10-minute runs, sustained-FPS metric, power reported. Prefer bandwidth reductions. |
| 6 | Kill switches don't reach the driver on Android; driconf arms have no runtime switch at all | Whole measurement protocol collapses | Paired builds are the primary A/B path (§6.4a). Corrected property derivation + ≤19-char tail budget (§3). |
| 7 | **A B1 arm silently never matches**, so its null result reads as "no effect" | Every profile conclusion is invalid | Probe patch 0101 (`force_vk_devicename` marker) must report Eden's real app/engine name **before** any B1 arm result is recorded; until then null results are logged "ambiguous", not "no effect". |
| 8 | We reimplement what upstream already has — this already happened three times (B2 cache default + keying, B6 CB flag, B7 conservative-LRZ opt-out) | Wasted effort, worse than upstream, harder rebases | Every backlog item begins with "verify whether this already exists in the pinned tree", executed **against a checkout**, not docs; reviewer explicitly checks for reinvention. |
| 9 | KGSL lacks features the patches assume (CP perf counters, kernel timelines) | Silent degradation or hard failure | Runtime probes with graceful fallback; document as UNCONFIRMED until a device owner reports. |
| 10 | We copy opaque "hacks" from other packagers to look competitive, or drift into compiler rewrites | Unmaintainable fork; never ships | No patch enters `patches/` without a problem/mechanism/risk/kill-switch/measurement entry; B8 Phase 2 gated on Phase 1 numbers; purple-turnip publishes no source so there is nothing to copy anyway. |
| 11 | Only one tester, one device, one route | Overfitting to a single sample | State sample size in every claim; solicit a second tester before promoting any arm. |

## 8. Phased milestones and exit criteria

**Phase 0 — Baseline (blocking).**
Tasks T0.1–T0.6. *Exit:* two identical baseline builds from a pinned SHA; a `.adpkg.zip` that a
device owner confirms boots TOTK with no regression vs. a known-good third-party build; a stored
10-minute baseline frametime log with its MANIFEST.

**Phase 1 — Infrastructure, then the probe, then config.**
`scripts/build.sh` with `--baseline/--with`; `scripts/package.sh`; `scripts/ab-test.sh` that prints
the run checklist and collects logs; `docs/INSTALL.md`, `docs/TUNING.md`. **Hard gate: probe patch
0101 must be built, run, and reported before any B1/B6/B7 arm result is recorded** — an unmatched
profile is indistinguishable from an ineffective one (risk 7). *Exit:* one command produces a valid
`.adpkg.zip`; 0101 has told us Eden's real `pApplicationName`/`pEngineName`; one B1 arm A/B run
(result may be "no measurable difference" — a valid, recorded outcome).

**Phase 2 — Boring wins (all zero-code).**
B6 (concurrent-binning driconf arm + `TU_DEBUG` cross-check), B2 (property-based cache enablement,
after its "does Eden already do this" verification), B4 phase (a) measurement via
`log_skip_gmem_ops`, B3 (a) expose autotune constants. *Exit:* B6 has a recommendation backed by
three-arm data; B2 shows verifiable cache hits and fewer > 25 ms frames on a warm run, or is
documented as ineffective/undeliverable and dropped; the autotune sweep table exists in
`docs/TUNING.md`.

**Phase 3 — Measurement-driven changes.**
B3 (b)(c) a740 autotune defaults, B4 (c)(d) targeted skips, B9 bounded profiling, B8 Phase 1 counters.
*Exit:* every arm promoted into `patches/series` cites a §6 result table; nothing is promoted without a
passing §6.5 visual check; reviewer sign-off on each TUNING entry.

**Phase 4 — High-risk, opt-in only.**
B7 (`disable_conservative_lrz` arm — only after both upstream preconditions are actually established
for TOTK, not merely asserted), B5 (KGSL timeline), B10 (present pacing), B8 Phase 2 only if Phase 1
data justifies it. *Exit:* each ships as an opt-in arm with a documented enable step, a clean
multi-hour session report for B5, and a clean 8-position screenshot set for B7. Anything without that
evidence stays out of `patches/series` and is labelled experimental. **B4, B5, B8 and B10 are
currently unimplemented by design** — rationale per item in `docs/TUNING.md` §6.

**Phase 5 — Release and honesty pass.**
`docs/REVIEW.md` at zero blocking findings; repo-wide grep for unqualified performance claims; a
`docs/TUNING.md` stating plainly which items were measured, by whom, on how many devices, and which
remain hypotheses. *Exit:* every item in `PROJECT_BRIEF.md` §5 ticked, including "no fabricated
benchmark claims anywhere in the repo."
