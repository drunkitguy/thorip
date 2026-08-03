thorip: KGSL timeline sync ENABLED (paired build of arm 0201)

PROBLEM
  Arm 0201 carries upstream MR !39751 with the timeline sync implementation gated
  off by default, to be enabled at runtime with THORIP_KGSL_TL. That makes the
  headline comparison depend on a runtime option actually reaching the process,
  and on Android it may not: app processes fork from zygote so getenv() often
  misses what a shell set, and while os_get_option() falls back to the property
  system, NOTHING IN THE DRIVER REPORTS WHICH PATH WAS SELECTED. There is no log
  line for it in the MR.

  So an identical A/B result from 0201 has at least FOUR explanations
  (REVIEW.md R6-31, expanded from two by the reviewer):
    1. the option was never set;
    2. it was set but never reached the process;
    3. it reached the process, but the kernel timeline probe failed, so SYNCOBJ
       was selected anyway - which is a real possibility because kernel timeline
       support is exactly what this project cannot verify;
    4. timelines genuinely make no difference.
  Only 4 is a result. `getprop` cannot separate them, because it proves the
  property is set, not that the driver read it. Arm 0201's header said "verify by
  an independent means" without naming one, and no such means exists today.

MECHANISM
  This patch is byte-identical to arm 0201 except that the thorip gate compiles
  with a default of true instead of false:
      if (debug_get_bool_option("THORIP_KGSL_TL", true) && ...
  Everything else - the whole MR, all five files - is the same.

  Measuring arm B therefore becomes "install this .adpkg.zip" rather than "set a
  property and hope it arrived". That is exactly the paired-build mechanism PLAN
  section 6.4(c) designates for knobs that cannot be trusted to reach an Android
  process, and it is the same reasoning that made --with= the primary A/B path for
  the driconf arms rather than the fallback.

  It eliminates explanations 1 and 2 above. It does NOT eliminate 3: if the kernel
  probe fails, this build still selects SYNCOBJ silently. That is why the fix
  worth doing next is a log line - see NEXT STEP.

RISK
  Identical to arm 0201's in every respect, and inherits its RISK section whole,
  including that the submit and bind paths are restructured unconditionally so
  neither this arm nor a gate-off 0201 build is stock behaviour, and including
  that IT HAS NEVER BEEN COMPILED.

  One risk this arm adds: it is the only patch in this repo whose compiled-in
  default is NOT upstream behaviour. That is correct for a paired measurement
  build and wrong for anything else. It is in patches/series.arms and must never
  enter patches/series; tests/test_series.py asserts no source arm is in the
  default series, and STATUS W6 requires an upstream default until a device owner
  has measured otherwise.

SUSTAINED-COST ANALYSIS
  Identical to arm 0201, except that the timeline path is the one taken by
  default, so this build's costs are the timeline path's costs rather than
  SYNCOBJ's. See 0201.

  HYPOTHESIS (unmeasured)
    Unchanged from 0201: direction only, magnitude not predicted. Reducing
    per-submit synchronisation overhead may reduce frametime VARIANCE more than
    mean frametime, because the cost removed is per-submit rather than per-pixel.
    Could equally be neutral or negative. Sign unknown.

KILL-SWITCH
  Build-level, and for a paired build that is the point: install arm 0201 (gate
  off) or a stock build instead. Both are one file swap in Eden's driver picker.

  Runtime, still available because the option is still read:
    env var        THORIP_KGSL_TL=0
    Android prop   setprop debug.mesa.thorip.kgsl.tl 0
  Do NOT use an empty value: os_get_android_option() returns a value only when
  __system_property_get() reports len > 0, so an empty property is
  indistinguishable from unset and the default - here true - would apply.

  Property forms and their lengths are as in arm 0201: debug. is 25 characters,
  vendor. 26, unprefixed 19, all inside bionic's 31 usable characters.

HOW TO MEASURE
  Use this arm as B in arm 0201's three-arm protocol, with no property set in any
  arm:
    A0  stock build, no thorip patch     genuine upstream behaviour
    A1  --with=0201                      SYNCOBJ + refactored submit path
    B   --with=0203  (this patch)        TIMELINE, if the kernel supports it

  A0 versus A1 remains THE CONTROL and is still run first: it tests whether the
  MR's unconditional submit-path refactor is behaviour-preserving. If A0 and A1
  differ beyond route noise, that difference is the result and nothing about B is
  interpretable.

  Reporting is as in 0201: p99 and p99.9 frametime, frametime STANDARD DEVIATION
  as the headline metric, last-minute versus first-minute means, the count of
  frames over 25 ms, battery percent, start/end skin temperature, and the count of
  crashes, hangs, black screens and device-lost events. Minimum 10 minutes per
  run, first 3 discarded, and a clean MULTI-HOUR session before recommending it.

  RESIDUAL AMBIGUITY, stated plainly: if B measures the same as A1, that is now
  either explanation 3 (the kernel probe failed and SYNCOBJ was selected) or
  explanation 4 (timelines make no difference). Those are still not separable from
  frametimes alone. Report "B == A1" as inconclusive between those two rather
  than as "timelines do not help".

NEXT STEP that closes the remaining ambiguity, for whoever has a toolchain
  Add one line at the selection site, immediately after the switch in
  tu_knl_kgsl_load() sets device->kgsl_sync_impl_type:

      mesa_logi("thorip: kgsl sync impl = %s",
                device->kgsl_sync_impl_type == TU_KGSL_SYNC_IMPL_TYPE_TIMELINE
                   ? "timeline" : "syncobj");

  The groundwork is done so this is a one-line change and not an investigation:
  util/log.h is already reachable from tu_knl_kgsl.cc via tu_common.h:42, and
  mesa_loge and mesa_logw are already called in this very file at lines 1235 and
  1821, so the logging idiom needs no new include and is correct usage here. It is
  deliberately NOT included in this patch because it is one more line of C that
  has never been compiled, and it belongs in the same commit as the first real
  build. Once present it makes both arms self-verifying and removes explanation 3
  from every future result.

VERIFIED-AGAINST-UPSTREAM
  yes, for application. Same method and same MR as arm 0201: the MR diff (sha256
  fff9242769d79fdad8633e8d9436d2f96ec3828641bdd009a33fde1a5e8d64f2, 46549 bytes,
  fetched independently from gitlab.freedesktop.org and from
  whitebelyash/AdrenoToolsDrivers and byte-identical) applied to a real checkout
  of 5db7111ffb9f932815baf7b299cd4db772e6d301, gate inserted, committed, and
  git format-patch --full-index. Re-checked with git apply --check and a real
  git am --3way against a pristine checkout of the same SHA.

  Touches the same five paths as 0201, all existing at the pinned SHA and all
  carrying full 40-character pre-image blobs that scripts/build.sh asserts before
  applying:
    src/freedreno/vulkan/tu_common.h
    src/freedreno/vulkan/tu_device.h
    src/freedreno/vulkan/tu_knl_kgsl.cc
    src/freedreno/vulkan/tu_queue.h
    src/vulkan/runtime/vk_semaphore.c

  The full enumeration of what the gate does NOT cover - the submit dispatcher,
  the four ungated submit-path hunks, kgsl_bind_finalize, kgsl_submitqueue_new's
  error path, and the one-line shared-runtime change in vk_semaphore.c - is in arm
  0201's header and applies identically here. It is not repeated so the two cannot
  drift.

  NOT COMPILE-TESTED. Same caveat as 0201 and just as strong: no NDK, meson or
  clang exists on this project, and this arm shares 0201's entire code surface.
  Build it before measuring with it.
