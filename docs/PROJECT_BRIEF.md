# Project Brief — "thorip" : Turnip fork for AYN Thor Pro

**This file is the single source of truth. All agents MUST read this before acting and MUST NOT
contradict verified facts below. If you believe a verified fact is wrong, escalate to the
project-manager agent rather than silently diverging.**

---

## 1. Verified hardware target (researched, confirmed)

| Property | Value |
|---|---|
| Device | AYN Thor **Pro** (dual-screen Android handheld) |
| SoC | Qualcomm **Snapdragon 8 Gen 2** (SM8550) |
| GPU | **Adreno 740** → Turnip codename **a740**, `GEN7` / a7xx family |
| GPU clock | 680 MHz |
| CPU | 1x GoldPlus @3.2GHz, 4x Gold @2.8GHz, 3x Silver @2.0GHz (8 cores) |
| RAM | 12 GB **LPDDR5X** (unified w/ GPU — matters for BO placement) |
| Storage | 256 GB UFS 3.1 |
| Main display | 6.0" 1080x1920 @ **120 Hz** |
| Second display | 3.92" 1080x1240 @ 60 Hz |
| Battery | 6000 mAh |
| OS | Android 13 baseline |

**Implications that MUST drive design decisions:**
- a740 is **GEN7**. Do NOT write a6xx-only or a750/a830-only codepaths as the primary path.
- a740 has on-chip **GMEM** used for tiled rendering. GMEM size and the tiling/binning
  heuristics are the single biggest perf lever for an emulator workload.
- Unified LPDDR5X memory: host-visible device-local memory is real here. Avoid needless
  staging copies.
- 120 Hz panel: present-mode and pacing choices are not cosmetic; they change frametime.
- Thermals in a 6000 mAh handheld are the real ceiling. A change that raises FPS but
  raises power may *lower* sustained FPS. Sustained > peak.

## 2. Workload target

- **Emulator:** Eden (Nightly), a Nintendo Switch emulator, Android build.
- **Reference game:** *The Legend of Zelda: Tears of the Kingdom* (TOTK).
- Driver is loaded by the emulator at runtime via **AdrenoTools** custom-driver loading,
  not installed as a system driver. Package format is the AdrenoTools driver zip
  (`.adpkg.zip`) containing `libvulkan_freedreno.so` + `meta.json`.
- Switch-emulator workloads stress: very high pipeline/shader creation churn, many small
  descriptor updates, frequent renderpass switches, geometry shaders / tessellation
  emulation, and heavy use of transform feedback + compute.

## 3. Upstream baseline

- Mesa (freedesktop) `main` / current release branch — Turnip is `src/freedreno/vulkan`.
- Community reference fork: `MrPurple666/purple-turnip` (~699 stars). Recent releases
  track latest Mesa, Vulkan ~1.4.x, and pull in Whitebelyash Mesa patches.
- Other reference packagers: `K11MCH1/AdrenoToolsDrivers`, `StevenMXZ/Adreno-Tools-Drivers`.
- Fork name for this project: **thorip** (Thor + Turnip). Driver soname must remain
  `libvulkan_freedreno.so` for AdrenoTools compatibility.

## 4. HARD ENVIRONMENT CONSTRAINTS (non-negotiable, do not pretend otherwise)

Verified on the host machine:
- git 2.54 ✅, Python 3.13 ✅
- **meson ❌, ninja ❌, Android NDK ❌, clang ❌, Mesa source tree ❌**
- **No AYN Thor Pro device available for testing.**
- Host OS is Windows 11. Turnip cross-compilation requires a Linux/WSL environment.

**Therefore:**
1. NO agent may claim a performance number it has not measured. No invented benchmarks,
   no "expected 30% uplift" presented as fact. Hypotheses must be labelled as hypotheses
   with a stated measurement method.
2. Deliverables must be **build-ready, not built**: a reproducible pipeline (Docker or WSL +
   NDK) that a user runs in one command to produce the `.adpkg.zip`.
3. Every optimization must ship with a way to **turn it off at runtime** (env var / driconf)
   so it can be A/B tested on real hardware, and a documented measurement procedure.
4. Patches must be real unified diffs against real upstream file paths in
   `src/freedreno/vulkan/`, not pseudocode.

## 5. Definition of Done

- [ ] `scripts/` contains a one-command reproducible build producing `libvulkan_freedreno.so`
      (arm64-v8a) and a valid `.adpkg.zip`.
- [ ] `patches/` contains discrete, individually-revertable, documented patches.
- [ ] Every patch states: problem, mechanism, risk, kill-switch env var, how to measure.
- [ ] `config/` contains a740-specific tuning + Eden/TOTK app profile.
- [ ] `docs/` explains install, A/B test procedure, and rollback.
- [ ] Reviewer agent has signed off with **zero** unresolved blocking findings.
- [ ] No fabricated benchmark claims anywhere in the repo.

## 6. Agent roles

- **planner** — owns `docs/PLAN.md`. Decides *what* to do and in what order. No code.
- **coder** — owns `src/`, `patches/`, `scripts/`, `config/`. Implements the plan.
- **reviewer** — harsh critic. Owns `docs/REVIEW.md`. Loops until zero blocking findings.
  Has authority to reject. Must be adversarial, not agreeable.
- **project-manager** — owns `docs/STATUS.md`. Keeps agents on the same goal, resolves
  contradictions, enforces section 4 constraints, prevents scope drift.

## 7. File layout (enforced; nothing in repo root)

```
docs/     PROJECT_BRIEF.md PLAN.md REVIEW.md STATUS.md INSTALL.md TUNING.md
patches/  NNNN-short-name.patch  (+ series file)
scripts/  build .sh, package .sh, ab-test helper
config/   a740 tuning, Eden/TOTK profile
src/      any new/added source files carried by the fork
tests/    validation harness
```
