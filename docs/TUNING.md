# TUNING — how to A/B a thorip knob, and what is actually known

Owner: **coder**. Install first: `docs/INSTALL.md`.

> **There are no measurements in this document.** Every result cell says
> `unmeasured`. That is not a placeholder to be filled with an estimate — it is
> the honest state of the project. Nobody here has an AYN Thor Pro
> (`PROJECT_BRIEF.md` §4), so the only numbers that may ever appear below are
> ones a device owner measured by following §3.
>
> Predicted **direction** appears only inside blocks marked
> `HYPOTHESIS (unmeasured)`. Predicted **magnitude** appears nowhere.

---

## 1. Status of every backlog item

| ID | Knob | Delivered as | Default | Measured? |
|---|---|---|---|---|
| B1 | Eden/TOTK driconf profile | arms 0101–0105 + `config/thorip-eden.conf` | off | unmeasured |
| B2 | Android on-disk shader cache | **not a deliverable** — power-user docs, §5 | off (upstream) | unmeasured |
| B3 | GMEM vs sysmem autotune | arms 0102, 0103 | off | unmeasured |
| B4 | Redundant tile load/store | not implemented — see §6 | n/a | unmeasured |
| B5 | KGSL timeline sync (MR !39751) | not implemented — see §6 | n/a | unmeasured |
| B6 | Concurrent binning | arm 0104 | off (upstream) | unmeasured |
| B6xB7 | CB + LRZ combined | arm 0106 | off (upstream) | unmeasured |
| B7 | LRZ retention | arm 0105 | off (upstream) | unmeasured |
| B8 | Pipeline creation cost | not implemented — see §6 | n/a | unmeasured |
| B9 | Autotune profiling overhead | partly subsumed by 0102/0103 — see §6 | n/a | unmeasured |
| B10 | Present path / pacing | not implemented — see §6 | n/a | unmeasured |

Four of the top items turned out to need **no source code at all**, because
upstream already exposes them as driconf keys. That is the single most useful
finding in this document and it is why `patches/` contains only data changes.

---

## 2. Corrections to PLAN, from reading the pinned tree

Each of these was verified in a real checkout of
`5db7111ffb9f932815baf7b299cd4db772e6d301` (mesa 26.2.0-rc3).

1. **B2 does not need a source patch.** `disk_cache_enabled()`
   (`src/util/disk_cache_os.c`) sets `disable_by_default = true` on Android but
   reads the override via `debug_get_bool_option("MESA_SHADER_CACHE_DISABLE", ...)`
   -> `os_get_option()` -> the property system. Upstream's comment gives the recipe:
   `mesa.shader.cache.disable=false` plus a writable `mesa.shader.cache.dir`.
   PLAN §5.6 is right that `-Dshader-cache-default` cannot re-enable it on Android;
   the conclusion that a patch is therefore required does not follow. See §5.
2. **The cache key is already correct.** `tu_device_get_cache_uuid()` already
   BLAKE3-hashes build id, `chip_id`, `uche_trap_base` and `compiler_options`, so
   PLAN B2's request to add build-id keying would be reinvention (STATUS W8).
3. **B6 is a driconf key, not just a `TU_DEBUG` flag.**
   `tu_allow_concurrent_binning` is declared in `tu_drirc_gen.py`, default `False`,
   because *"it regresses performance on desktop games"* — which does not cover a
   Switch emulator on a740. That is what makes arm 0104 worth running.
4. **B7 has an upstream-supported switch.** `disable_conservative_lrz` is
   declared in `tu_drirc_gen.py`, with per-game opt-out as the documented
   intent. The hand-written `tu_lrz.cc` change PLAN B7 scoped is unnecessary for
   the blend + depth-write case, which is the large one. PLAN's risk rating
   stands.
5. **The Android property names in PLAN §3 are wrong.** The real mapping inserts
   `mesa.`, so `THORIP_FOO` becomes `debug.mesa.thorip.foo` — see §4.3. A wrong
   property name fails silently, which is why this matters.
6. **`executable=` matching is UNPROVEN, not proven-dead.** This entry
   previously claimed it "cannot work here" and `tests/check_driconf.py` enforced
   that. Half the argument was verified, half was inference (REVIEW.md R1-3).
   Verified: `tu_init_dri_options()` populates `driConfigFileParseParams` with
   only `driverName`/`applicationName`/`applicationVersion`/`engineName`/
   `engineVersion`, and the struct has no `execname` member. **Not** verified:
   that executable matching is therefore dead — `driParseConfigFiles()` sets
   `execName` independently, from `MESA_DRICONF_EXECUTABLE_OVERRIDE` else
   `util_get_process_name()` → `getprogname()` on the `DETECT_OS_ANDROID` arm.
   Whether bionic's `getprogname()` yields the package name in a zygote-forked
   app is unknown in either direction, and `Process.setArgV0()` exists precisely
   to rename app processes. Since the package name is the one candidate value
   knowable without guessing, arm 0101 now probes it with two dedicated blocks,
   and `check_driconf.py` warns rather than rejects.

   **Hazard**, found while implementing this and disclosed rather than left to be
   discovered: unlike `applicationName`/`engineName`, `execName` is **not**
   NULL-normalised, `util_get_process_name()` can return NULL, and
   `parseAppAttr()` calls `strcmp()`/`regexec()` on it with no NULL check.
   Upstream uses neither attribute anywhere. Tolerable in a diagnostic probe the
   owner removes afterwards; not in a measurement arm, which
   `tests/test_artifacts.py` now enforces.
7. **B9's premise is largely already upstream.** `get_optimal_mode()` in
   `tu_autotune.cc` already returns early for renderpasses with fewer than 5
   draws unless `TUNE_SMALL` is set, so those never reach `attach_rp_entry()` and
   emit no `ZPASS_DONE` instrumentation at all. The `mod_flag` comment says so:
   *"Try tuning all RPs with <= 5 draws, ignored by default."* The overhead B9 set
   out to bound is already bounded by default. What is untuned is the **value** 5
   (and BIG_GMEM's 10), which is what arm 0202 exposes - a sweep instrument, not an
   optimisation. Third item after B2 and B6 where the work was already upstream.

8. **A per-app profile does reach the driver on Android.** `use_xmlconfig` is
   forced off for Android in the top-level `meson.build`, and `meson.options` says
   of it: *"If disabled, the default driconf file is hardcoded into Mesa."*
   `driconf_static.h` is generated from `00-turnip-defaults.conf` and
   `xmlconfig.c` calls `parseStaticConfig()`, so the profile is compiled in and
   needs no filesystem. Flip side: `~/.drirc` and `DRIRC_CONFIGDIR` are dead on
   Android, so changing the profile requires a rebuild.

---

## 3. The A/B procedure (do not shorten this)

`scripts/ab-test.sh --arm=NNNN` builds both arms and writes a results template
with these tables pre-filled.

### 3.1 Fixed conditions — record all of them, every run

Device model and build number; Android version; Eden version and its full
settings snapshot (renderer, resolution scale, async GPU, async presentation,
pipeline worker count, frame limiter); TOTK version and update/DLC state; the
`.adpkg.zip` filename and its `MANIFEST.txt` sha256; fixed screen brightness;
airplane mode on; no other apps running; **starting battery at 80% or above**;
**charger unplugged** (charging changes thermal behaviour); ambient temperature;
device rested to ambient before each run.

### 3.2 The route

Write down one deterministic 10-minute route from a fixed save file, step by
step, and then never change it. Do a throwaway run first to learn it. A route you
cannot repeat within a few percent is not a route.

### 3.3 Runs

Run **A** (baseline), then **B** (the arm), then **A again** to detect drift.
Between runs close Eden and let the device cool to within 2 degrees C of its
pre-run temperature. **Discard the first 3 minutes of every run** as warm-up.
Minimum run length is 10 minutes. This is not negotiable: the metric this project
optimises is sustained frametime, and a 60-second benchmark cannot see thermal
throttling at all.

### 3.4 What to report

Per arm: **p99** and **p99.9 frametime (ms)**; **mean frametime over the FIRST
minute after warm-up**; **mean over the LAST minute**; **the difference between
those two**, which is the sustained-performance number; frametime standard
deviation; count of frames over 25 ms; battery percent consumed; start and end
skin temperature; any crash, hang or device-lost event.

Average FPS on its own is not an acceptable report and will be rejected.

### 3.5 Verdict rules

- An arm is **promising** only if it wins on **p99 frametime and on the
  last-minute sustained figure**, and does not lose on battery percent consumed.
- **A win in the first minute with a loss in the last minute is a regression.**
- If A and A-again disagree materially, the test is void — the route or the
  thermal state was not controlled. Redo it.
- State the sample size in any claim. One device and one tester is one sample.

### 3.6 Visual check

Mandatory for arms 0105 and 0106. Eight fixed positions: dense foliage, water
surface, shrine interior (heavy blending), a fire/particle effect, a menu overlay,
the Depths, a sky/cloud view, and a scene with visible shadows. Capture both arms
at identical camera positions. **Any visible difference rejects the arm regardless
of frametime.**

---

## 4. How to set a knob on the device

There are three paths. They are not equally reliable, and which ones work is
partly unverified.

### 4.1 The three paths

| Path | Needs root? | Verified? |
|---|---|---|
| (a) Paired builds — build the arm in, switch drivers in Eden | no | mechanism verified; the arms apply cleanly |
| (b) Android property via `adb shell setprop` | usually yes | mapping read from source; not exercised on device |
| (c) Environment variable | depends on Eden | unverified — see below |

**Path (a) is the primary mechanism** and the reason `--with=` exists: it always
works, needs no root, and is what PLAN §6.4(c) prescribes. Path (c) is unreliable
because app processes fork from zygote rather than being `exec`ed, so `getenv()`
often misses what a shell set; Mesa falls back to properties in `os_get_option()`.
Whether Eden offers a driver-environment field is **unverified**.

### 4.2 Arm 0101 — determine whether a profile matches at all

Run this before interpreting any other arm. Build `--with=0101`, install it, and
read the GPU name Eden reports:

> **Remove this build after reading the result**, and **do not measure with it**.
>
> Two separate reasons, both binding:
> 1. Arm 0101 contains a control section matching `.*`, so it renames the reported
>    GPU for **every** Vulkan app on the device that loads this driver, not just
>    Eden. It is a diagnostic, never a shipping build.
> 2. **No frametime log from a 0101 build is admissible.** Eden may key its own
>    workarounds on the reported GPU name, so a renamed device can change emulator
>    behaviour and confound the very number being measured.
>
> This is a project rule, not just advice about this arm: **no measurement arm may
> set `force_vk_devicename`.** 0101 is the sole exception, which is exactly why its
> output is diagnostic data and never performance data.
> `tests/test_artifacts.py` asserts that no other patch sets it.

| Reported GPU name | Conclusion | Next step |
|---|---|---|
| `thorip-probe-ENGINE-eden` | `pEngineName` matched `[Ee]den` | app-scoped driconf works; arms are valid |
| `thorip-probe-ENGINE-yuzu` | `pEngineName` matched `[Yy]uzu` | works; Eden kept yuzu's engine string |
| `thorip-probe-APPNAME-eden` | `pApplicationName` matched `[Ee]den` | works; engine name did not match |
| `thorip-probe-APPNAME-yuzu` | `pApplicationName` matched `[Yy]uzu` | works; Eden kept yuzu's app string |
| `thorip-probe-CONTROL-only` | **driconf works, but none of our regexes matched** | Eden's strings are something else. Find the real ones and fix the regexes in every arm. The arms are currently inert. |
| unchanged (e.g. `Adreno (TM) 740`) | **the static driconf machinery is not applying at all** | B1 collapses. Every knob must go through §4.3 properties instead. Re-rank the backlog. |

Sections apply in file order and the last match wins, so a specific marker
overrides the control, and the marker names the **last** matching block rather
than the only one.

**Why the control row exists.** Without it the last two rows are
indistinguishable — both show an unchanged device name — yet they imply opposite
next steps. `application_name_match=".*"` matches unconditionally because
`xmlconfig.c` normalises a missing name to `""` and matching is unanchored
`regexec()`, so it fires even for an app that passed no `VkApplicationInfo`. A
driver-global option would be cleaner, but `driconf.dtd` declares
`<!ELEMENT device (application | engine)*>`, so an `<option>` cannot sit under
`<device>`; a `.*` match is the closest legal equivalent.

**This probe gates arms 0102–0105, not just B1.** Until it reports, a null result
from any of them is ambiguous between "this setting does nothing" and "the
section never matched", and must be logged as *ambiguous* — never as "no effect".

Arm 0101 is deliberately **zero-added-fault-risk**: it matches only on
`applicationName` and `engineName`, both of which `xmlconfig.c` NULL-normalises
(`:1352`, `:1354`) and both of which upstream's own conf exercises heavily.
Because it gates five other arms, it has to be the least fragile artifact in the
repo (REVIEW.md R2-28).

### 4.2b Arm 0107 - second-stage `executable=` probe

**Run this only if 0101 reported `thorip-probe-CONTROL-only`.** In every other
outcome it answers a question you no longer have, and it carries a fault risk
0101 does not.

If 0101 says CONTROL-only, the application/engine-name approach is inert for Eden
and the remaining candidate is `executable=` matching on the process name - the
one candidate whose value (`dev.eden.eden_emulator`, obtainable with
`adb shell pm list packages | grep -i eden`) is knowable without guessing.

| Reported GPU name | Conclusion | Next step |
|---|---|---|
| `thorip-probe-EXECEXACT` | `executable=` matched the package id exactly | **best outcome** - rewrite the arms to use `executable=`, stop guessing at `VkApplicationInfo` strings |
| `thorip-probe-EXECREGEX` | `executable_regexp=` matched the process name | executable matching works; read the real process name and pin it |
| `thorip-probe-EXEC-CONTROL` | driconf works; executable matching did **not** match | all three key families exhausted. B1 collapses to the property path in section 4.3 |
| name unchanged | static driconf not applying - contradicts 0101 | something differs between the two builds; re-run 0101 |
| **Eden fails to start Vulkan** | `execName` was NULL | **this IS the result**, not a thorip bug. It proves `executable=` must never be used in a measurement arm. Report it. |

**Why this is a separate arm.** `execName` is not NULL-normalised
(`xmlconfig.c:1356`, unlike `:1352`/`:1354`), `util_get_process_name()` can return
NULL, and `parseAppAttr()` calls `strcmp()` at `:773` and `regexec()` at `:779` on
it **unguarded**. Upstream uses neither attribute. Likelihood is low (bionic sets
`__progname` from `argv[0]`) but coupling it to 0101 risked losing the CONTROL to a
crash. After a fault, `setprop mesa.driconf.executable.override thorip-probe`
forces `execName` non-NULL - which then tests matching *given a known execName*.

**A third key, `blake3`, is deliberately not probed.** `parseAppAttr():767` hashes
`util_get_process_exec_path()`, i.e. `/proc/self/exe`, which for every
zygote-forked Android app is the same `app_process` binary. It cannot distinguish
Eden from any other app and is useless here. Recorded so nobody investigates it
later. It also explains why `tests/check_driconf.py` accepts `blake3` while
`driconf.dtd` does not list it: `parseAppAttr()` really does handle it.

### 4.3 Property names, and a trap

`os_get_android_option()` in `src/util/os_misc.c` builds the property name like
this: if the option name does not already begin with `MESA_`, prepend `mesa.`;
then map `_` to `.` and lowercase everything; then try the prefixes `debug.`,
`vendor.`, and none, in that order.

The trap: both the intermediate name and the final prefixed name are built in a
`char[PROP_NAME_MAX]` buffer, with `strlcpy` and `strlcat`. `PROP_NAME_MAX` is
**32** — verified in bionic's `libc/include/sys/system_properties.h` line 119,
`#define PROP_NAME_MAX 32` (the same header defines `PROP_VALUE_MAX 92` at line
50). That leaves 31 usable characters plus the NUL, so a longer name is silently
truncated and the lookup simply fails. Longer option names therefore only work in
the **unprefixed** form, and some do not work as properties at all.

The mechanism above is read from source. The per-option verdicts in the table are
**arithmetic derived** from it, not observed on a device: verify the effect rather
than trusting the row.

| Option | Property to use | Note |
|---|---|---|
| `MESA_SHADER_CACHE_DISABLE` | `debug.mesa.shader.cache.disable` | 31 chars, just fits |
| `MESA_SHADER_CACHE_DIR` | `debug.mesa.shader.cache.dir` | fits |
| `MESA_SHADER_CACHE_MAX_SIZE` | `mesa.shader.cache.max.size` | unprefixed only |
| `TU_DEBUG` | `debug.mesa.tu.debug` | fits |
| `force_vk_devicename` | `debug.mesa.force.vk.devicename` | fits |
| `tu_dont_care_as_load` | `debug.mesa.tu.dont.care.as.load` | 31 chars, just fits |
| `tu_autotune_algorithm` | `mesa.tu.autotune.algorithm` | unprefixed only |
| `disable_conservative_lrz` | `mesa.disable.conservative.lrz` | unprefixed only |
| `tu_allow_concurrent_binning` | **not settable as a property** | name too long in every form; use `TU_DEBUG=nocb` / `forcecb`, or the env var |

Individual driconf options are overridable this way, but the function that makes
an override beat a **matching driconf section** is `parseOptConfAttr()`, not
`driParseOptionInfo()` (corrected per REVIEW.md R1-8 — the earlier citation was
wrong, and this is the single claim every arm's kill-switch rests on).

* `driParseOptionInfo()` applies `os_get_option()` over the **built-in default**
  and runs *before* any conf section is parsed. It cannot establish precedence
  over a profile.
* `parseOptConfAttr()` takes an
  `else if (os_get_option(cache->info[opt].name))` branch that **discards the
  conf value**, and logs
  `ATTENTION: option value of option %s ignored.`

That second message — *"option value ... ignored"*, not *"default value ...
overridden by environment"* — is the string to look for as on-device
confirmation that your override was seen.

### An empty property value is indistinguishable from unset

`os_get_android_option()` returns a value only when `__system_property_get()`
reports `len > 0`. So `setprop <key> ""` leaves `os_get_option()` returning NULL
and the override branch is never taken.

**Consequence, and it applies to every row in the table above:** setting a
property to the empty string is *never* a valid way to ask for upstream
behaviour anywhere in this repo. Use a real value, or change the build. This was
a live defect — arm 0101 documented `setprop debug.mesa.force.vk.devicename ""`
as its kill-switch, which is a verified no-op (REVIEW.md R1-1).

The bare **env-var** form differs and does work: `getenv()` returns a non-NULL
empty string, so `force_vk_devicename=` as an environment variable does take the
branch. That asymmetry is why the two paths are documented separately.

Note also that `TU_DEBUG=nocb` / `forcecb` are applied in
`tu_init_dri_options()` **after** driconf parsing, so `TU_DEBUG` always wins over
arm 0104. That is what makes it a reliable kill-switch.

---

## 5. B2 — on-disk shader cache: power-user documentation, NOT a thorip deliverable

> **Read this framing before the recipe.** B2 is **not a shipped optimization**
> and thorip does not enable anything here. Turning the cache on requires setting
> two Android properties, which needs root or an ADB-accessible debug property.
> Unless Eden sets them itself — **unverified** — an ordinary user cannot use
> this at all. So B2 is documentation for power users, and its practical
> deliverability is in question regardless of whether it turns out to help.
>
> thorip carries **no disk-cache patch**: not because a patch was ruled out on
> merit, but because the prerequisite question (does Eden's own cache already
> make this redundant?) is unanswered, and answering it does not require code.

It is **off by default upstream on Android** and thorip does not change that.

```bash
adb shell setprop debug.mesa.shader.cache.disable false
adb shell setprop debug.mesa.shader.cache.dir /data/user/0/dev.eden.eden_emulator/cache/mesa
```

Then fully restart Eden.

Caveats, all real:

- The directory must be **readable and writable by Eden itself**, or
  `disk_cache_generate_cache_dir()` returns NULL and the cache stays off silently.
  The package id is corroborated only by APK listings; confirm with
  `adb shell pm list packages | grep -i eden`.
- `setprop` needs root or a debuggable build, and there is no non-root equivalent
  without a source patch.
- **This may be entirely redundant.** Eden has its own pipeline and shader cache;
  whether the driver-level one adds anything is **unverified**, and PLAN B2 makes
  answering that a gating task. Answer it before writing code.
- **A stale cache is worse than no cache** — deleting it is step one of any
  weird-rendering investigation (`docs/INSTALL.md` §5).

**HYPOTHESIS (unmeasured).** Mechanism: with the cache inert, every launch re-runs
ir3 compilation for every pipeline, and pipeline-creation stalls are the dominant
felt problem in Switch emulation. Predicted direction: a warm run may show fewer
long frames than a cold run, and less CPU compile work is thermally positive.
Direction only, no magnitude, and the effect may be zero if Eden's own cache
already covers it. Measurement: wipe the cache, run the §3.2 route, repeat it
without wiping, and compare the count and total duration of frames over 25 ms plus
time-to-first-input and cache directory size.

---

## 6. Implementation status of the non-driconf items

Each of these is a decision, not an omission.

- **B4 (redundant tile load/store): NO C PATCH, deliberately.** This is the one
  target from the C work order that is not implemented. PLAN B4(a) puts measurement
  first and `TU_DEBUG=log_skip_gmem_ops` already reports how many GMEM ops upstream
  skips - nobody has run it, so there is **no evidence any redundant case exists on
  a740**. A skip in `tu_pass.cc`/`tu_clear_blit.cc` that wrongly drops a needed load
  produces the flickering/stale-content artefact class, the worst outcome available
  here, so writing one now would be a corruption-prone change justified by nothing.
  It stays unwritten until the skip counts exist. (PLAN also lists
  `tu_dont_care_as_load` as a lever here; it is the opposite - it *adds* tile loads,
  as a correctness workaround for engines that confuse the two load ops.)

  **Priority ruling, recorded so it is not lost** (reviewer round 5, upholding the
  deferral but stating the counter-argument): B4 has the **clearest mechanical path
  to lower sustained power** of anything in the backlog, because less tile traffic
  is unambiguously less DRAM energy, and sustained frametime under thermal limit is
  this project's stated metric. So the deferral is about evidence, not merit. **The
  moment `TU_DEBUG=log_skip_gmem_ops` shows many unskipped redundant loads on a
  real device, B4 jumps ahead of both C arms.** First in line once evidence exists;
  last in line until then.
- **B5 is arm 0201.** Upstream MR !39751 verbatim plus one hunk gating it behind
  `THORIP_KGSL_TL`, default off. Provenance is its strongest property: the GitLab MR
  diff and `whitebelyash/AdrenoToolsDrivers`'s `patches/39751.diff` were fetched
  independently and are byte-identical (sha256 `fff9242769d79fda...`, 46549 bytes),
  so nothing was reimplemented. Still the highest-risk arm here: sync bugs present
  as hangs, GPU resets or intermittent corruption, it depends on kernel support
  nobody here can probe, and **it has never been compiled**.

  **The gate does not revert the patch** (REVIEW.md R5-30). It controls which sync
  implementation is *selected*; the MR also restructures the submit and bind paths
  unconditionally, so a gate-off build runs upstream's SYNCOBJ sync through a
  refactored, never-compiled submit path rather than stock code. There is no
  evidence the refactor is wrong - it is upstream's own work and nobody has shown
  it changes behaviour - but that is an assumption, not a verified fact, so the
  protocol tests it: **three arms, A0 stock vs A1 = --with=0201 vs B = --with=0203,
  with A0-vs-A1 as the control run first.** If A0 and A1 differ, that difference is
  the result and nothing about B is interpretable. The full ungated-hunk
  enumeration is in 0201's header.

  **Arm B is a paired build, not a property** (REVIEW.md R6-31). Arm 0203 is 0201
  with the gate compiled on. An identical A1/B result had FOUR explanations: the
  option was never set; it was set but never reached the zygote-forked process; it
  reached the process but the kernel probe failed so SYNCOBJ was selected anyway;
  or timelines make no difference. Only the last is a result, and `getprop` proves
  the property is set, not that the driver read it. Installing 0203 removes the
  first two; the third remains, so **"B equals A1" is inconclusive between "the
  kernel probe failed" and "timelines do not help"**. One `mesa_logi()` line at the
  selection site would close it - exact line and verified preconditions are in
  0203's header.
- **B9 is arm 0202**, but not as scoped: upstream already skips small-renderpass
  instrumentation by default (§2 item 7), so a second bounding mechanism would be W8
  reinvention. 0202 exposes the two hardcoded draw-count thresholds for sweeping,
  defaults equal to upstream's constants. Try the zero-code arms first.
- **B8 (pipeline creation cost).** Phase 1 is instrumentation and PLAN §4 rule 4
  forbids always-on counters. Better done by whoever can build.
- **B10 (present pacing).** STATUS W9 is right: the driver sits below Android WSI,
  so pacing belongs to SurfaceFlinger, Choreographer and Eden. Recommendation, not
  a patch: set Eden's frame limiter to 30, toggle async presentation, and look for a
  bimodal 8.3/16.6 ms histogram as the signature of a mismatch.
- **A disk-cache source patch for non-root users.** Justified in principle (§5 needs
  `setprop`) but blocked on the "is Eden's own cache already enough" question.
  Premature by PLAN's own ordering.

---

## 7. Results

Nothing here yet. Every arm is **unmeasured**. Each gets its own row filled in
from the template `scripts/ab-test.sh --arm=NNNN` generates into `docs/results/`.

Per-arm rationale, risk and measurement procedure live in the patch headers
(`patches/NNNN-*.patch`), which is the artifact a device owner reads; this table
is only the index and the gate list.

| Arm | Status | Gate that must pass before a result counts |
|---|---|---|
| 0101 probe | unmeasured | none - run this FIRST; it gates 0102-0106. No perf data admissible. |
| 0107 exec probe | unmeasured | run **only** if 0101 reports CONTROL-only. No perf data admissible. |
| 0102 prefer_sysmem | unmeasured | thermally negative by mechanism; must clear PLAN §4 rule 3's higher bar |
| 0103 prefer_gmem | unmeasured | bandwidth-neutral-to-reducing, so it wins ties with 0102 on thermals |
| 0104 concurrent binning | unmeasured | three arms incl. `TU_DEBUG=nocb` as a control reproducing stock |
| 0105 non-conservative LRZ | unmeasured | **mandatory** §3.6 8-position visual set, AND evidence stock loses to conservative LRZ. Both, per upstream. |
| 0106 CB + LRZ | unmeasured | 0104 and 0105 each recorded first, and 0105's visual set passed. Inherits that gate. |
| **0201 KGSL timeline** (C) | unmeasured | **build it first - never compiled.** A0 vs A1 (stock vs 0201) is the refactor control and runs first. Frametime std dev is the headline metric, plus a clean MULTI-HOUR session with zero hangs/device-lost. |
| **0203 KGSL timeline ON** (C) | unmeasured | paired build of 0201 with the gate compiled on, so arm B needs no property. Same caveats; same visual/stability gates. |
| **0202 autotune thresholds** (C) | unmeasured | **build it first - never compiled.** Try 0102/0103 and `TU_AUTOTUNE_FLAGS=tune_small` first; if none move sustained frametime, close B9 as a negative result. |
| B2 shader cache | unmeasured | gated on whether Eden's own cache makes it redundant (§5) |

A null result from any of 0102-0106 must be logged **ambiguous**, never "no
effect", until 0101 reports - "this setting does nothing" and "the section never
matched" are indistinguishable before then.

## 8. Only one arm per build (measured constraint)

Every driconf arm inserts at the same anchor in `00-turnip-defaults.conf`, just
before the closing `</device>`, so **any two arms conflict** — including two that
are semantically independent and sit in different `series.arms` groups.

Measured, not assumed: all 20 ordered pairs of the five original arms were applied
back to back with `git am --3way` against a pristine checkout of the pin, and every
pair failed on the second patch. `build.sh` therefore refuses a second `--with=`
before it checks for a toolchain, and `tests/test_series.py` asserts that refusal.
The `<group>` column is experiment metadata, **not** the exclusion boundary.

Two ways forward when you want more than one setting:

- **Comparing arms** — build one package per arm and A/B the packages: the
  paired-build method of PLAN §6.4(c), and the only one available without root.
- **Testing a combination** — write one patch that sets both (0106 for CB+LRZ,
  0203 for timeline-on). Do not stack arms.
