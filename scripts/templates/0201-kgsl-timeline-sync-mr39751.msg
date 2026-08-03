thorip: KGSL timeline synchronization (upstream MR !39751), default

PROBLEM
  Turnip's KGSL backend synchronises submissions with a syncobj-style path. A
  timeline-based path exists as upstream MR !39751. Switch emulators submit many
  small command buffers per frame and synchronise heavily, so per-submit sync
  overhead is CPU work on a device whose CPU is simultaneously running JIT
  recompilation. PLAN B5 rates it a plausible frametime-VARIANCE win rather than
  a throughput win. Whether it helps here is unmeasured.

MECHANISM
  This patch is upstream MR !39751 applied verbatim, plus ONE thorip hunk that
  makes the new path opt-in.

  Provenance, which is the strongest part of this patch and the reason B5 was
  worth attempting at all:
    * Source: https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/39751.diff
    * Also carried by whitebelyash/AdrenoToolsDrivers as patches/39751.diff
    * Both copies were fetched independently and are BYTE-IDENTICAL:
      sha256 fff9242769d79fdad8633e8d9436d2f96ec3828641bdd009a33fde1a5e8d64f2
      46549 bytes. So the community copy is exactly the upstream MR, and this
      patch is not a reimplementation of anything.

  The MR adds: KGSL timeline ioctl wrappers (create/destroy/signal/wait/query),
  an enum tu_kgsl_sync_impl_type of SYNCOBJ or TIMELINE, a vk_kgsl_timeline sync
  type plus a binary type layered on it, a per-queue timeline id, submit paths
  for both implementations, and a runtime probe at KNL load that selects between
  them. It also relaxes one condition in vk_semaphore.c.

  The thorip hunk changes exactly one line of the MR's selection logic in
  tu_knl_kgsl_load(). Upstream:
      if (kgsl_timeline_create_ioctl(fd, 0, &dummy_timeline_id) == 0) {
  thorip:
      if (debug_get_bool_option("THORIP_KGSL_TL", false) &&
          kgsl_timeline_create_ioctl(fd, 0, &dummy_timeline_id) == 0) {
  With the option off the probe ioctl is not issued and
  device->kgsl_sync_impl_type stays TU_KGSL_SYNC_IMPL_TYPE_SYNCOBJ, so the new
  timeline sync implementation is never selected.

  WHAT THE GATE DOES NOT COVER (corrected per REVIEW.md R5-30). An earlier version
  of this header said that with the option off the patch "changes no behaviour" and
  that "nothing else is altered". Both were false, and the false claim mattered more
  than the code does, because the measurement protocol was built on it.

  The option gates WHICH SYNC IMPLEMENTATION IS SELECTED. It does not revert the
  patch. The MR also restructures code that runs on every submit regardless of the
  option, and the SYNCOBJ path a gated-off build takes is the refactored version of
  the original function rather than the original:

    * kgsl_queue_submit() becomes a dispatcher switching on kgsl_sync_impl_type;
      the old body becomes the syncobj variant. Even with the gate off,
      submissions run through moved and rewritten code.
    * Three hunks in that path delete more than they add.
      @@ -1465,38 +2052,13 @@ (+5/-30) replaces the inline profiling-buffer
      allocation - the tu_suballoc_bo_alloc, the kgsl_command_object array
      construction and the profiling_buffer memset - with
      `struct kgsl_profiling profiling = { 0 };`, a kgsl_profiling_alloc() call and
      a #if HAVE_PERFETTO tu_perfetto_begin_submit(). @@ -1613,42 +2174,8 @@
      (+2/-36) and @@ -1544,7 +2106,6 @@ (-1) remove the matching cleanup and fail
      paths. None of it is behind the option; it runs whenever
      u_trace_submission_data is non-NULL.
    * @@ -1559,11 +2120,11 @@ (+3/-3) rewrites lines in the same path.
    * kgsl_bind_finalize() is restructured at @@ -1386,19 +1881,111 @@ (+100/-8),
      ungated.
    * kgsl_submitqueue_new() at @@ -58,21 +144,27 @@ changes its error handling
      from `return ret` to `goto fail` and factors teardown into a new
      kgsl_submitqueue_destroy() helper. The timeline creation inside it IS gated;
      the error-path restructure is not.
    * src/vulkan/runtime/vk_semaphore.c is a one-line ungated change in SHARED
      runtime code: vk_sync_semaphore_import_types() tests type->import_sync_file
      instead of type->export_sync_file when deciding whether to advertise
      VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_SYNC_FD_BIT. It reads as an upstream bug
      fix, an import capability having been derived from an export hook. BENIGN AT
      THIS PIN, verified rather than assumed: vk_kgsl_sync_type at
      tu_knl_kgsl.cc:1252-1270 sets BOTH .import_sync_file (line 1268) and
      .export_sync_file (line 1269), so the advertised handle_types are identical
      either way. It would stop being benign if a sync type ever set one without
      the other.

  Compiled but never selected with the gate off, listed for completeness: the
  tu_common.h include, the new struct fields in tu_device.h and tu_queue.h, the
  timeline ioctl wrappers, the new get_relative_ns() helper, and the ~390 lines of
  vk_kgsl_timeline / vk_kgsl_binary sync types.

  Accurate summary: with the option off you get upstream's SYNCOBJ sync
  implementation, reached through a refactored submit path that is INTENDED to be
  equivalent and has never been compiled or run. Note carefully what is NOT being
  claimed here - there is no evidence the refactor is wrong. It is upstream's own
  work, it is under review there, and neither this project nor the reviewer could
  show it changes behaviour. The defect being corrected is the earlier claim of
  certainty, not the code. Arm A0 below exists to turn that assumption into a
  measurement.

RISK
  HIGHEST-RISK PATCH IN THIS REPO, on two independent axes.

  1. It is C, and IT HAS NEVER BEEN COMPILED. This project has no NDK, no meson
     and no clang (PROJECT_BRIEF section 4), so unlike every 01xx data patch this
     one could fail to build outright. That is a materially different risk class
     from a driconf XML change and it is not covered by "the patch applies
     cleanly". What HAS been checked, by reading the pinned tree rather than by
     compiling: util/u_debug.h is already included by tu_knl_kgsl.cc (line 22),
     so debug_get_bool_option needs no new include; the same idiom appears at
     tu_knl.cc:412 and tu_knl_drm_virtio.cc:1231, so it is correct Mesa usage
     here; dummy_timeline_id is declared by the MR's own earlier hunk; and the
     inserted expression is a single boolean && with balanced parentheses inside
     an existing if. Those checks reduce the chance of a syntax or type error;
     they do not eliminate it, and they say nothing about the MR's own 46 KiB of
     new code compiling against this exact tree.

  2. Synchronisation bugs are the worst failure class available. They present as
     hangs, GPU resets, or intermittent corruption that reproduces only under
     load, not as a clean error at startup. They also depend on kernel timeline
     support that cannot be probed without the device. The MR is under review
     upstream and may still be revised.

  3. THE GATED-OFF ARM IS NOT STOCK BEHAVIOUR. Per MECHANISM, the submit and bind
     paths are restructured unconditionally, so a build carrying this patch with
     THORIP_KGSL_TL unset runs refactored, never-compiled code rather than what a
     stock build runs. The refactor is upstream's, is intended to be equivalent,
     and nobody has shown otherwise - but "intended to be equivalent" is not
     "verified equivalent", and the protocol below tests it instead of assuming it.
     That is what arm A0 is for.

  Consequently this arm must never be promoted toward default without a clean
  multi-hour session report from a device owner, and a device-lost or hang count
  of zero is a precondition, not a nice-to-have.

SUSTAINED-COST ANALYSIS
  What it spends: nothing in bandwidth or GMEM residency. The intended effect is
  to REDUCE per-submit CPU work, which on a thermally limited handheld is the
  favourable direction (PLAN section 4 rule 3 prefers CPU and bandwidth
  reductions over clock-consuming changes). Less CPU work in the submit path also
  competes less with Eden's JIT for the same cores.
  What it could spend instead: kernel-side timeline bookkeeping whose cost is
  unknown to us, and a different allocation pattern for sync objects. With the
  option OFF the cost is provably zero, because the probe is short-circuited away
  and the selection lands on the same branch as an unpatched build.

  HYPOTHESIS (unmeasured)
    Direction only, magnitude deliberately not predicted: reducing per-submit
    synchronisation overhead may reduce frametime VARIANCE more than it changes
    mean frametime, because the cost it removes is per-submit rather than
    per-pixel. It could equally be neutral, if submit-path CPU time is not on the
    critical path for this workload, or negative if kernel timeline handling is
    slower than syncobj on this kernel. Sign unknown.

KILL-SWITCH
  Default is OFF in the sense that matters for safety: the option defaults to
  false, so the timeline sync implementation is never selected unless asked for and
  the probe ioctl is not even issued. The patch is in patches/series.arms and never
  in patches/series, so no default build contains any of it.

  It is NOT a full revert. Turning the option off does not undo the submit-path
  refactor described under MECHANISM. The only way to get stock behaviour is a
  build that does not carry this patch. Say so when reporting results.

  To ENABLE for a test:
    env var        THORIP_KGSL_TL=1
    Android prop   setprop debug.mesa.thorip.kgsl.tl 1
  To force OFF again:
    env var        THORIP_KGSL_TL=0
    Android prop   setprop debug.mesa.thorip.kgsl.tl 0
  Build-level:     install a build without --with=0201.

  Property-name budget, computed rather than assumed:
  os_get_android_option() prepends "mesa." because the name does not start with
  "MESA_", maps '_' to '.', lowercases, then tries "debug.", "vendor." and "" in
  that order into a char[PROP_NAME_MAX] buffer. bionic's PROP_NAME_MAX is 32, so
  31 usable characters plus NUL.
    debug.mesa.thorip.kgsl.tl    25 chars  fits
    vendor.mesa.thorip.kgsl.tl   26 chars  fits
    mesa.thorip.kgsl.tl          19 chars  fits
  All three forms work, which is why the name is THORIP_KGSL_TL and not
  THORIP_KGSL_TIMELINE, whose vendor. form would be 32 characters and silently
  truncated. Precision, per REVIEW.md R5-30: a truncated vendor. form would not by
  itself make an option unreachable, because os_get_android_option() tries
  debug. then vendor. then unprefixed and an earlier form would still resolve.
  Requiring all three to fit is stricter than strictly necessary, and deliberately
  so - every property form this repo documents should actually work, not just some
  of them. The name was chosen against that budget before it was written.

  NOTE: do NOT try to disable this by setting the property to the empty string.
  os_get_android_option() only returns a value when __system_property_get()
  reports len > 0, so an empty property is indistinguishable from unset and the
  default would apply. Use 0.

HOW TO MEASURE
  THREE arms, not two, because the gated-off build is not stock (REVIEW.md R5-30):

    A0  stock build, no --with=0201        genuine upstream behaviour
    A1  --with=0201, THORIP_KGSL_TL unset  SYNCOBJ + refactored submit path
    B   --with=0203                        TIMELINE, gate compiled on

  Arm B is the PAIRED BUILD 0203, not this patch plus a property (REVIEW.md
  R6-31). A property cannot be confirmed to have reached a zygote-forked Android
  app and the driver logs nothing about the path it selected, so a property-driven
  arm B left four explanations for an identical result. Installing 0203 removes
  two of them. See 0203's header for the residual one and the one-line mesa_logi()
  that would close it.

  A0 VERSUS A1 IS THE CONTROL, and it is the comparison to run first. It converts
  "the refactor is behaviour-preserving" from an assumption into a measurement.
    * If A0 and A1 agree within route noise, the refactor looks neutral on this
      device and B then measures what this arm is meant to measure, SYNCOBJ versus
      TIMELINE.
    * If A0 and A1 differ beyond route noise, that difference IS the result.
      Nothing about B is interpretable until it is understood. Report the A0-vs-A1
      delta and stop; do not proceed to B, and do not attribute the delta to the
      timeline path, which is not even selected in either arm.

  Confirm the option actually took effect rather than inferring it from the
  numbers. The MR adds no startup log line naming the selected path, so "A1 equals
  B" is ambiguous between "no effect" and "the option never reached the process" -
  which on Android is a real possibility. Verify by an independent means before
  concluding either way.

  Then PLAN section 6.3, minimum 10 minutes per run, first 3 minutes discarded,
  A0 then A1 then B then A0 again to detect drift:
  Report per arm: p99 and p99.9 frametime, frametime STANDARD DEVIATION (the
  headline metric for this arm, since the hypothesis is about variance), mean
  frametime over the LAST minute versus the FIRST minute after warm-up, count of
  frames over 25 ms, battery percent consumed, start and end skin temperature,
  and - mandatory for this arm - the count of crashes, hangs, black screens and
  device-lost events.

  Additional gate before this arm may be recommended at all: one clean
  MULTI-HOUR session with zero hangs and zero device-lost events. A 10-minute run
  is not sufficient evidence of stability for a synchronisation change.

VERIFIED-AGAINST-UPSTREAM
  yes, for application. Generated by applying the MR diff named above to a real
  checkout of 5db7111ffb9f932815baf7b299cd4db772e6d301 obtained from the
  github.com/sailfishos-mirror/mesa mirror, inserting the single thorip hunk,
  committing, and running git format-patch --full-index. Re-checked afterwards
  with git apply --check and a real git am --3way against a pristine checkout of
  the same SHA.

  Paths touched, all five verified to exist at the pinned SHA and all five
  carrying full 40-character pre-image blobs that scripts/build.sh asserts before
  applying:
    src/freedreno/vulkan/tu_common.h
    src/freedreno/vulkan/tu_device.h
    src/freedreno/vulkan/tu_knl_kgsl.cc
    src/freedreno/vulkan/tu_queue.h
    src/vulkan/runtime/vk_semaphore.c
  Note the MR's own pre-image blobs differ from the pin for four of those five
  files - it was authored against a different base - yet it still applies
  cleanly, which is why this patch is regenerated against our pin rather than
  carried as the raw MR diff.

  NOT COMPILE-TESTED, and for a C patch that is a much stronger caveat than it is
  for the data patches. See RISK item 1. The first person with a toolchain should
  build this arm before anyone attempts to measure it.
