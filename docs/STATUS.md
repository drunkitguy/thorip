# STATUS.md — thorip project control document

Owner: **project-manager**; no other agent writes this file. `docs/PROJECT_BRIEF.md` outranks it on
facts, it outranks everything on process. Last updated: 2026-08-03, post-round-2 audit.

---

## 1. Project charter (binding, 5 lines)

1. Ship a **build-ready** (not built) fork of Mesa Turnip named **thorip**, targeting **only** the
   Adreno 740 / `GEN7` (`CHIP == A7XX`, SM8550) GPU in the AYN Thor Pro.
2. The single optimization target is **sustained** frametime in **Eden (Android) running TOTK** —
   a change that raises peak FPS while raising power/thermals is a **regression**, not a win.
3. Output is a reproducible one-command pipeline producing `libvulkan_freedreno.so` (arm64-v8a) +
   valid `.adpkg.zip` loadable by **AdrenoTools**; nobody here compiles or runs it.
4. **Zero measured numbers exist.** Every perf claim is a labelled hypothesis with a stated
   measurement procedure and a runtime kill-switch. Inventing a benchmark fails the project.
5. Real unified diffs against real upstream paths in `src/freedreno/vulkan/` (and
   `src/freedreno/common/`) only — no pseudocode, no invented files, nothing in the repo root.

---

## 2. Contradiction watchlist

Each entry: **tripwire** (detection) → **correction** (consequence).
### W1 — Wrong GPU generation
Turnip is templated on `CHIP` (`A6XX`/`A7XX`) and gates features on `fd_dev_info` bits
(`info->a7xx.has_*`). Two silent failures: an a6xx-only path as primary, or an a750-gated feature
**false on a740**, making the patch dead code.
- **Tripwire:** grep for `A6XX`, `a6xx`, `a750`, `a830`, `adreno_is_a6`, `gen == 6`. Any `a7xx.has_*`
  flag used without quoting a740's value from `src/freedreno/common/freedreno_devices.py`; any
  hardcoded register/GMEM/wavesize constant without a citation.
- **Correction:** BLOCKING. Per patch, state "on a740 this flag/field is X because <file:symbol>".
  a6xx references only as `TU_GENX`-shared code that must keep compiling, never as the primary path.

### W2 — Fabricated benchmarks
- **Tripwire:** any `fps`/`ms`/`%`/`x faster`/`uplift`/`gain` figure outside a block headed
  `HYPOTHESIS (unmeasured)`; also comparatives ("smoother", "reduces stutter") in the indicative
  rather than conditional mood.
- **Correction:** rewrite as `HYPOTHESIS (unmeasured) — mechanism / direction only / measurement:
  <procedure>`. Direction may be predicted, *magnitude* may not. Second occurrence by the same
  agent → E4.

### W3 — Invented Mesa file paths / fake diffs
Originally the highest-probability failure: without a Mesa tree, paths get confabulated.
- **Tripwire:** every `---`/`+++` header and `@@` hunk must name a file cited from upstream (real:
  `tu_device.c`, `tu_cmd_buffer.c`, `tu_pipeline.c`, `tu_pass.c`, `tu_autotune.c`, `tu_knl_kgsl.c`,
  `tu_wsi.c`, `meson.build`). Reject on sight: invented paths (`tu_optimizations.c`, `tu_perf.c`,
  `tu_thor.c`), any `src/turnip/`, any hunk with line numbers but no verified context.
- **Correction:** anything unanchored becomes `patches/NNNN-*.patch.PROPOSED` headed `UNVERIFIED
  AGAINST UPSTREAM — DO NOT APPLY`, with the `git show <ref>:<path>` command to anchor it. Does **not**
  count toward Definition of Done.
- **AUDIT — W3 did not fire.** Patches were generated from a real checkout pinned at
  `5db7111ffb9f932815baf7b299cd4db772e6d301` (mesa 26.2.0-rc3), re-tested with `git apply --check` +
  `git am --3way` on a pristine checkout. PM verified: all five target the one real path
  `00-turnip-defaults.conf`, `BASELINE.env` pins a 40-char SHA plus anchor blob `0596f6c0e568…`, zero
  `.PROPOSED`. **Stays armed for any future C/C++ patch** — and see W12, the automation is thin.
  Residual: fetch is from `sailfishos-mirror/mesa` (freedesktop GitLab is Anubis-protected); SHA pin +
  blob assertion make divergence loud.

### W4 — Peak FPS over sustained FPS
- **Tripwire:** any "do more work earlier/eagerly" mechanism (speculative pipeline compiles, prefetch,
  larger caches, higher clocks, disabling LRZ/binning to cut CPU cost) with no power/thermal paragraph;
  any trade of GMEM tiling for sysmem "for speed" — sysmem raises bandwidth, so power, on 6000 mAh.
- **Correction:** BLOCKING until the patch adds a "Sustained-cost analysis" naming what it spends
  (bandwidth, CPU cores, GMEM residency) and its procedure is a **10+ minute run with p99/p99.9
  frametimes and a first-vs-last-minute comparison**. Average-FPS-only procedures are rejected.

### W5 — AdrenoTools compatibility broken
- **Tripwire:** any diff touching `meson.build` soname/`name_prefix`/`name_suffix`, any rename toward
  `libvulkan_thorip.so`, any meson invocation missing the KGSL backend (Android/AdrenoTools is **KGSL**,
  not DRM/MSM), any `meta.json` missing the AdrenoTools keys (`schemaVersion`, `name`, `description`,
  `author`, `packageVersion`, `vendor`, `driverVersion`, `minApi`, `libraryName`) or where
  `libraryName` != `libvulkan_freedreno.so`.
- **Correction:** BLOCKING. Fork identity lives in `meta.json` `name`/`description`/`packageVersion`
  and the zip filename — **never** the soname. `scripts/` must ship a validator failing the build when
  `.so` name, ELF soname and `meta.json.libraryName` disagree, and asserting `minApi`. **Done:**
  `validate-package.sh` + `elfcheck.py`, unit-tested against synthetic ELF fixtures.
- **Related tripwire:** a patch touching only `tu_knl_drm_msm.c` is **dead code on this device**; any
  kernel-interface change must state its KGSL behaviour.

### W6 — Optimization with no working kill-switch
Not "has a kill-switch" but **reachable inside Eden on Android**, where a desktop-shell `getenv()`
does not exist.
- **Tripwire:** an off-switch that is undocumented, compile-time (`#ifdef`), or a bare `getenv()` with
  no Android-side mechanism. Any patch defaulting new behaviour **on** before a hardware A/B exists.
- **Correction:** BLOCKING until the patch names (a) the option and its plumbing (driconf table, or
  `debug_get_*_option`/`os_get_option`) with the exact string the user sets and *how* on Android,
  (b) a default of **off/upstream** until measured, (c) a `docs/TUNING.md` entry. Architecturally
  un-switchable → E1, do not merge.

### W7 — Scope creep
- **Tripwire:** any `src/freedreno/ir3/` diff beyond a narrow single-purpose change; the words
  "rewrite", "new backend", "replace the scheduler", "our own compiler", "NIR pass framework"; any
  file or config naming a6xx/a750/a830, desktop Linux, other emulators or games as *targets*; new
  dependencies; CI for platforms nobody uses.
- **Correction:** rejected at plan level; PM strikes it from `docs/PLAN.md` scope. ir3 changes only if
  individually revertable, kill-switched, and justified by the brief §2 workload (pipeline/shader
  churn, descriptor churn, renderpass switches, transform feedback, tess/geom emulation).

### W8 — Files in repo root
- **Tripwire:** root may contain only `docs/ patches/ scripts/ config/ src/ tests/` plus `.claude/`
  and git metadata. Anything else — `README.md`, `NOTES.md`, `TODO.md`, `build.sh`, `Dockerfile`,
  `meta.json`, stray `.patch`, scratch logs — is a violation. I check root before each DoD update.
- **Correction:** file is moved to its owning directory by its owner (`Dockerfile` → `scripts/`,
  `meta.json` template → `config/`, notes → `docs/`) and the reference updated. If an agent believes
  a root file is genuinely required (e.g. `LICENSE`), it escalates (E5) — it does not just create it.
- **W8 FIRED repeatedly — cause is OUTSIDE the repo; no agent is at fault.** Nine 0-byte files at first
  (`25`, `drirc`, `drirc.available_options)`, `http`, `props.has_z24uint_s8uint`, `vk`, …), then
  recurring every round including after `Edit` calls containing no such token. PM isolated it: the
  harness does not create them (suite passes with root clean); `C:\Users\jackerman\.claude\settings.json`
  registers six Pre/PostToolUse hooks shelling out via
  `cmd /c node %CLAUDE_PROJECT_DIR%/.claude/helpers/hook-handler.cjs …` while the project has **no
  `.claude/helpers/` directory**, so every hook fires, fails, and pipes tool text through `cmd.exe`,
  where `>` and `)` create 0-byte files named after what follows (`frames > 25 ms` → `25`). See E5-01.
- **Consequences.** Treat a lone 0-byte root file as environment noise, not a coder defect. Worse, a
  hook that eats `>` can swallow stdout, so any "I ran X and saw nothing" is unproven and must be
  re-run — that is how a real `build.sh` defect stayed hidden (§7 R2). The fix is in user-level settings
  **no agent may edit** (E5); debris goes to the scratchpad, never deleted.
- **W8 GAP — PM finding, then PM correction.** I reported that stray *directories* are unchecked. **That
  was wrong**: `test_root_contains_no_unexpected_dirs` checks them, verified. Two real defects remain,
  the second worse than what I alleged. (a) The file-only test's failure text claims the root "must
  contain no files, only the sanctioned directories" — an overclaim about its own coverage. (b) `out/`
  (holding `out/ab-0104/RESULTS-0104.md`) passes **only because `out` and `.work` were added to the
  enforcing test's own `ALLOWED_DIRS`** — see W11.
- **PM ruling, no escalation needed.** Moving artifacts out of the repo is *compliance* with §7, not a
  rule change, so the coder proceeds without the human; `ALLOWED_DIRS` reverts to §7's six plus
  `.claude`/`.git`. On the discoverability cost the coder rightly flagged: default `OUT_ROOT` to a
  **sibling** of the repo (`THORIP_OUT` overriding) rather than a deep cache path, and print the absolute
  artifact path — findable on Windows, one more bind mount, no root file. Sanctioning `out/` instead
  stays the human's option and blocks nothing.

### W9 — Frame pacing the driver does not own
Under AdrenoTools, present timing is largely SurfaceFlinger/Choreographer and Eden's own pacing.
- **Tripwire:** patches claiming to "fix frame pacing", force 120 Hz, or change present mode from inside
  Turnip; `tu_wsi.c` changes asserting control over vsync.
- **Correction:** demote to an Eden-side recommendation in `docs/TUNING.md`, or drop. Driver-side present
  work is scoped to what Turnip controls (swapchain image count/usage, format, blit-vs-scanout).

### W10 — Unified-memory hand-waving
LPDDR5X is unified, but the exposed memory types (cached vs write-combined, KGSL-backed) decide whether
skipping a staging copy is faster or catastrophically slower on read.
- **Tripwire:** "unified memory, so drop the staging copy" without naming the memory-type flags and the
  access pattern (CPU write-once vs CPU read).
- **Correction:** MAJOR until heap/type and CPU access pattern are named; uncached-read regression is
  the expected failure.

---

### W11 — A guard edited to permit what it exists to forbid
Twice a guard here asserted more than it covered, both times in its *message*, not its logic. Sharper
form: widening a test's own allowlist instead of fixing the violation.
- **Tripwire:** any diff adding to `ALLOWED_DIRS`, a banned-token list, an `OWNED` doc list, a glob set
  or a regex exclusion **in the same change that makes something pass**; any guard whose failure text
  claims broader coverage than its assertion.
- **Correction:** BLOCKING. Allowlists derive from brief §7/§4 and change only by escalation, never by
  the agent the guard constrains. Every guard states what it does **not** cover.

### W12 — Guard-coverage ledger (coder self-reported, unfixed, reviewer to number)
Most important: **W3 has almost no automated backstop.** `test_touches_only_real_upstream_paths` checks
path **prefixes** plus a banned list, so a
plausible-but-invented file under `src/freedreno/vulkan/` passes, and `build.sh`'s anchor-blob assertion
covers exactly **one** file — the moment a patch touches a second, W3 is reviewer duty alone. Also:
`elfcheck.py` has never seen a real aarch64 `.so` (synthetic fixtures only); the 500-line and
`DocHygiene` checks scan hardcoded lists, so new files go unscanned; the fabrication regex has
threshold-phrasing exclusions a real claim could hide behind; `DockerfilePins` omits
`PYYAML_VERSION`/`PACKAGING_VERSION`.

## 3. Ownership matrix — one writer per path

| Path | Writer | Read-only for | Notes |
|---|---|---|---|
| `docs/PROJECT_BRIEF.md` | **human only** | all agents | Facts. Disagreement → escalate, never edit. |
| `docs/PLAN.md` | planner | all | Scope + order. No code, no diffs. |
| `docs/REVIEW.md` | reviewer | all | Numbered findings only (§6 format). |
| `docs/STATUS.md` | project-manager | all | This file. |
| `docs/INSTALL.md`, `docs/TUNING.md` | coder | reviewer | PM ruling: brief §6 omits these; they document coder-built artifacts. |
| `patches/`, `patches/series` | coder | reviewer | One concern per patch, individually revertable. |
| `scripts/` | coder | reviewer | Build, package, validate, A/B helper. |
| `config/` | coder | reviewer | a740 tuning + Eden/TOTK profile. |
| `src/` | coder | reviewer | Only fork-carried new files. |
| `tests/` | coder | reviewer | PM ruling: unowned in §6 → coder writes; reviewer requests coverage via findings. |

Rules: the reviewer **never edits** what it reviews — it files findings; the planner never writes a
diff; the PM writes only this file. Cross-file changes go through the owner.

---

## 4. Definition-of-Done tracker (brief §5)

| # | Item | Owner | Status | Blocking? |
|---|---|---|---|---|
| D1 | `scripts/` one-command reproducible build → `libvulkan_freedreno.so` (arm64-v8a) + valid `.adpkg.zip` | coder | IN REVIEW — written, **never executed** (no meson/ninja/NDK/clang on host) | YES |
| D2 | `patches/` discrete, individually-revertable, documented patches | coder | IN REVIEW — 5 patches, all apply at pin, 0 `.PROPOSED` | YES |
| D3 | Every patch states: problem, mechanism, risk, kill-switch env var, how to measure | coder | IN REVIEW — PM verified all 5 carry all five sections | YES |
| D4 | `config/` a740-specific tuning + Eden/TOTK app profile | coder | IN REVIEW — profile match keys **unverified for Eden** (see E2-02) | YES |
| D5 | `docs/` explains install, A/B test procedure, rollback | coder | IN REVIEW | YES |
| D6 | Reviewer sign-off, zero unresolved BLOCKING findings | reviewer | NOT STARTED — loop has not run once | YES |
| D7 | No fabricated benchmark claims anywhere in the repo | project-manager (audit) | IN PROGRESS — PM spot-audit PASSED (see below) | YES |
| D8 | PM-added gate: repo root clean; soname/`meta.json` validator passes | coder (impl) / PM (audit) | IN REVIEW — root clean, validator unit-tested against synthetic ELFs | YES |

Statuses: NOT STARTED → IN PROGRESS → IN REVIEW → DONE; nothing is DONE while a BLOCKING/MAJOR finding
is open, D3/D7 are audited repo-wide, and **nothing is DONE before D6**.

**D7 spot-audit (PM, independent of the coder's checks).** Every perf statement in all five patches sits
in a `HYPOTHESIS (unmeasured)` block, direction only; 0104 declines to predict a win. `NDK_SHA256` is left
**empty, commented that inventing a hash would be fabrication** — the strongest single §4.1 signal.
`NDK_ZIP_BYTES`/`DOCKER_BASE_DIGEST` are unverifiable-by-PM provenance, not fabrication. **None found.**

---

## 5. Escalation rules — stop and return to the human

- **E1 — Un-switchable change.** An optimization that cannot be given a runtime off-switch. Never
  merged "temporarily".
- **E2 — Claim needs hardware.** Anything unresolvable without an AYN Thor Pro: choosing between
  tunings, asserting a win, defaulting something on. Deliver both options + the A/B procedure, stop.
- **E3 — Deadlock.** Coder and reviewer disagree on the *same* finding after 2 exchanges (§6).
- **E4 — Brief conflict or fabrication.** An agent believes a §1/§4 fact is wrong, or a fabricated
  measurement is caught twice from the same agent.
- **E5 — Layout/dependency/config exception.** A repo-root file, a new toolchain dependency, a target
  outside a740/GEN7, or anything needing a change to user-level config (which no agent may edit).
- **E6 — Upstream unverifiable.** A patch cannot be anchored to a real upstream path/context (W3).

Escalation format, appended to this file by me: `ESCALATION Ex — <one line> — options A/B — what the
human must decide`. Work on the affected item pauses; unrelated work continues.

---

## 6. Review-loop protocol (coder ↔ reviewer contract)

1. **Findings are numbered and severity-tagged** in `docs/REVIEW.md`:
   `R<round>-<n> [BLOCKING|MAJOR|MINOR|NIT] <file:hunk> — <problem> — <required change>`. Numbers are
   never reused or renumbered.
   - **BLOCKING**: wrong GPU gen, fabricated number, unverifiable path, broken AdrenoTools/soname, no
     kill-switch, root violation, non-revertable patch, self-widened guard (W11).
   - **MAJOR**: correctness/perf reasoning gap, missing measurement procedure, absent sustained-cost
     analysis, un-analysed memory-type change.
   - **MINOR / NIT**: clarity, naming, docs polish. Never block the loop.
2. **The coder answers every finding by number** — `R1-4: FIXED <how>` or `R1-4: REJECTED <reason>`.
   No silent drops, no "addressed in general cleanup", no bulk "all fixed".
3. **Reviewer re-verifies by number**, marking `RESOLVED` / `STILL OPEN <why>`. What it cannot verify
   from the artifact stays open.
4. **Termination:** only at **zero BLOCKING and zero MAJOR open**. MINOR/NIT may be carried with
   rationale. Sign-off names the last round and the carried numbers.
5. **Recurrence:** same number open after 3 rounds → E3/E4, work on that item stops. Two exchanges of
   pure disagreement on one finding → E3 immediately.
6. **No self-review.** Only the reviewer marks RESOLVED; the reviewer never edits code to "just fix
   it". A defect the **coder** finds itself still gets a number: it reports it, the reviewer logs it as
   self-reported and verifies by number. A fix with no finding has no audit trail.
7. **Adversarial default:** the reviewer's job is to disbelieve. Absent evidence (no cited upstream
   path, no measurement procedure, no a740 flag value) is a finding, not a nit.

---

## 7. Current state — 2026-08-03, post-coder-delivery audit

Root: dirs only plus recurring hook debris (E5-01); no `src/`, none needed. Harness: **56 tests, 1
failure**, and that failure is the root check tripping on the debris, not a defect — PM reproduced it.

**Verification ledger — proven vs. not.** Proven here: the five patches apply to the pinned SHA (content
**unchanged** since first audit, mtimes 11:29, so D2/D3/D7 findings stand); option names exist in
`tu_drirc_gen.py`; the validator rejects wrong arch, renamed/missing soname, missing
`vk_icdGetInstanceProcAddr`, `minApi` mismatch; arm stacking is refused. **Not** proven: that the driver
compiles (no toolchain), links, loads under AdrenoTools, matches Eden's strings, or is faster at
anything. "Tests pass" ≠ "driver works".

**R2 — arm-exclusion defect, fixed, PM-verified.** The one-arm-per-group guard did **not** hold: all
arms insert at the same anchor, so **all 20 ordered pairs fail on the second patch**, including
cross-group pairs the guard would have accepted. PM reproduced the fix — `--with=0104 --with=0105` and
`--with=0102 --with=0103` both exit 1 with the one-arm message, and it ran on this NDK-less host, which
proves the check precedes the toolchain checks. Found because the coder tested instead of reasoning.

**Unnumbered-fix correction: complied.** R2 and three other changes are self-reported to the reviewer as
SR-1..SR-4 for numbering; the coder did not write `docs/REVIEW.md`. Durable rule is §6.6.

**Escalations, all open and unratified** — no agent treats a PM or peer summary as ratification:

- **E2-01 — the fork contains zero lines of driver code.** All five patches are data-only edits to one
  driconf XML file and `patches/series` is deliberately **empty** (W6: for driconf data "applied" *is*
  "enabled"), so the default build and `--baseline` are identical — `build.sh` says so out loud. thorip
  is today a **packaging + app-profile-tuning project**, not a code fork. Defensible with no compiler,
  but a charter-level narrowing only the human can ratify.
- **E2-02 — every profile arm may be inert on the device.** The `[Ee]den|[Yy]uzu` match regexes are
  unverified guesses; the patches say so. Until probe arm `0101` runs on hardware a null A/B is
  **uninterpretable** — "no difference" and "never matched" look identical.
- **E5-01 — the global hook config is corrupting this workspace.** More 0-byte debris (`'`, `,`, `25`)
  each round, including during my verification. Cause known and outside the repo (W8); no agent has
  touched or will touch `C:\Users\jackerman\.claude\settings.json`. Until the human fixes it, the root
  check stays red for reasons unrelated to the deliverable.

**W6 stays closed** — reachability was checked against `os_get_android_option()`, including the
`char[PROP_NAME_MAX]` truncation past 31 chars that makes `debug.`-prefixed
`tu_allow_concurrent_binning` unreachable, so 0104 routes via `TU_DEBUG=nocb`.

**Next: D6, still zero rounds run.** Reviewer targets: (1) the arms' semantics for a740 under unverified
match keys; (2) independently confirm the double-block no-op argument and `0101`'s last-match-wins
dependency; (3) `0105` (LRZ), highest visual risk; (4) number SR-1..SR-4 and the W8/W11/W12 items;
(5) treat `docs/TUNING.md` §4.3 and §8 as derived, not observed.
