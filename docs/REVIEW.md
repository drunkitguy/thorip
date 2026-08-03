# REVIEW.md — thorip adversarial review

## Round 8 — final, 2026-08-03 18:22Z

**Verdict: ACCEPTED. Zero BLOCKING, zero MAJOR, one carried NIT (R8-34).**

**Final sign-off (STATUS §6.4):** reviewer signs off at round 8 with zero BLOCKING and zero MAJOR
open, and one carried NIT, **R8-34**, whose rationale for carrying is recorded below.

| Finding | Status |
|---|---|
| R7-32 MAJOR | **RESOLVED** — structurally, and the structure is verified |
| R7-33 MINOR | **RESOLVED** |
| R8-34 NIT | **NEW — carried** |

### R7-32 [MAJOR] RESOLVED — and this is the first fix in eight rounds I could verify by execution

The claim "the generator is the source of truth" is normally unfalsifiable in a repo like this. Pinned
commit dates make it checkable, and I checked it rather than reading it. I provisioned a real Mesa
checkout at the pinned SHA (depth-1 fetch of `5db7111f…`, 12,813 files, correct
`tu_knl_kgsl.cc` blob) and ran `scripts/regen-kgsl-arms.sh` **twice**:

| Artifact | committed | run 1 | run 2 |
|---|---|---|---|
| `0201-kgsl-timeline-sync-mr39751.patch` | `7d008bd92428f74e` | `7d008bd92428f74e` | `7d008bd92428f74e` |
| `0203-kgsl-timeline-sync-enabled.patch` | `fe5b33585e3c20ab` | `fe5b33585e3c20ab` | `fe5b33585e3c20ab` |

Byte-identical, and identical to what is committed. The generator genuinely reproduces its own
artifacts, so the source-of-truth claim is true and not merely asserted. Determinism via pinned
`GIT_AUTHOR_DATE`/`GIT_COMMITTER_DATE` is what makes this testable at all, and it is the most important
property added this round.

`emit_arm 0201 … false` / `emit_arm 0203 … true` really is one code path, with gate insertion factored
into `scripts/insert_kgsl_gate.py`, and the generator runs `check_paired_arms.py` on its own output
before exiting (`848 shared added lines, 99 shared removed lines`, one differing token).

**The MR content-hash refusal fires.** I set `MR_SHA256` to zeros and re-ran: it fetched, compared, and
aborted with exit 1 and the actionable message — including the instruction that a revision means
0201's ungated-hunk enumeration must be re-verified rather than assumed. I also corrupted the cached
diff, which correctly caused a re-fetch and repair rather than a false pass; the post-fetch hash check
is the real gate and it works.

**The pair-equivalence checker is not vacuous — I proved it by injection, as in rounds 3 and 5:**

| Fixture | Result |
|---|---|
| untampered pair | PASS |
| extra **code** line injected into the diff body of 0203 | **FAIL** |
| both arms compiling the same default | **FAIL** |
| extra **comment** line injected into the diff body | PASS |

The failure message names the drifted line and points at the generator: *"The arms have drifted — most
likely one was regenerated without the other… regenerate BOTH arms with scripts/regen-kgsl-arms.sh."*

### R7-33 [MINOR] RESOLVED

`scripts/regen-eden-profile.sh` is committed, `config/thorip-eden.conf:101` names it by path, and the
instruction is followable end-to-end: I ran it twice and it reproduces the committed file
byte-identically (`f5544b8a8fc1d3c0` for committed, run 1 and run 2). Selection is genuinely **by
content** — it reported "regenerated from 7 driconf arm(s): 0101, 0107, 0102, 0103, 0104, 0105, 0106",
correctly excluding all three `02xx` C arms, so a numbering accident cannot splice C into the XML. The
two commit-message bodies living in `scripts/templates/*.msg` keeps each generator inside the 500-line
limit without dropping prose, and the `500`-line guard itself is untouched — every file under
`tests/`, `scripts/`, `config/`, plus `INSTALL.md` and `TUNING.md`, is within it.

Incidental confirmation that the R1-3 downgrade works as intended: the profile run emitted two
`WARN` lines for `executable`/`executable_regexp` with the full hazard explanation, and did not reject.

### R8-34 [NIT, NEW — carried] nothing in the offline suite checks that the committed patches match the generator's output

The suite cannot run the generators — they need network access and a Mesa checkout, which the harness
deliberately does not require. So "generator output == committed artifact" is verified only when a human
runs it, as I did this round. `check_paired_arms.py` covers the drift that matters for measurement
validity (the two arms diverging), but a hand-edit applied *identically to both* patches would preserve
the pair invariant while diverging from the generator and from the pinned MR.

Carried as a NIT rather than a finding because the residual is narrow — editing two 56 KB patches
identically by hand is not a realistic accident, and the blob gate, the W3 path manifest and `git am`
still constrain the result. I considered filing it higher and decided against it; adding weight here
would be inflation.

**Cheap mitigation for whoever adds CI:** have `regen-kgsl-arms.sh` write its output sha256s to a small
committed manifest, and add an offline test asserting the committed patches hash to those values. That
converts "a human ran it once" into a checked invariant with no network dependency.

### Judgement: do the generators remove the second artifact, or relocate the problem?

Asked plainly, so answered plainly: **they relocate it, but to a strictly and materially better place.
The coder's framing is about 80% right, and the 20% is worth stating.**

What is genuinely eliminated is the *0201↔0203* invariant. That pair is no longer two things maintained
in parallel; both are outputs, and the "regenerate one, forget the other" path — the exact failure I
described in R7-32 — no longer exists, because `emit_arm` is called twice from one script. That is
removal, not detection.

What remains is that a generator plus a committed artifact are still two things that must agree. The
coder concedes this ("a generator cannot stop a hand-edit") and keeps the test, which is the honest
position. So the count of agreement-invariants did not go to zero; it went from *N pairwise* to *one
kind*.

Three reasons that relocation is a real improvement rather than a shell game:

1. **The new invariant is checkable in one command; the old one needed a bespoke comparator.** "Does
   the generator reproduce the artifact?" is answered by running it and diffing — I did it in one step.
   "Do these two 56 KB patches differ only in one token?" required writing `check_paired_arms.py` with
   comment-stripping and multiset logic, and getting its *fixtures* right, which the coder initially did
   not and neither did I. Determinism is what buys this, and without pinned dates the claim would be
   untestable and the fix would be theatre.
2. **The failure mode moved from silent to loud.** The old drift kept the suite green because each
   patch was internally consistent. The new residual — edit the generator, forget to re-run — produces
   an artifact that visibly no longer matches its source the moment anyone re-runs it.
3. **It stops the invariant count growing.** A third variant used to add a new pairwise relationship;
   now it adds one `emit_arm` line.

The generalisation the coder drew — that this review's most persistent defect is "two artifacts that
must agree, where only one is checked", across R1-5, R5-30, R7-32 and its own generator-vs-artifact
drift — is correct and is the most useful thing to come out of eight rounds. I would sharpen it in one
way: the fix that actually works is not "add a check" and not "add a generator", it is **make one
artifact derivable from the other and make the derivation deterministic.** A generator without
reproducible output would have created a third unverifiable claim. This one has reproducible output, so
it created a verifiable one.

### Round-8 verifications

- 106/106 green; root contains only the five sanctioned directories plus `.claude`; no hook debris.
- All **ten** patches re-verified from scratch after the generators rewrote patch files: every declared
  pre-image blob matches the real tree, all ten apply with `git am --3way`.
- The repo is byte-identical to its pre-round state after all my runs — which is itself the proof that
  regeneration is idempotent.
- No guard exempted; nothing load-bearing lost moving `PairedArms` to its own module (the suite grew
  97 → 106, consistent with 9 added tests, and no previously-passing assertion disappeared).

### A disclosure about my own method

My first attempt at the code-injection fixture **passed vacuously**, and for the same reason the coder's
did: my anchor string did not match anything in the diff body, nothing was injected, and my `print`
statement fired unconditionally and told me it had worked. I only caught it because I ran `cmp` against
the untampered copy before trusting the PASS. That is the second time this session my measuring
instrument matched something that looked like the thing instead of the thing — the first being the
`grep` that counted attribute names in header prose in round 5.

Recording it because it is the same class the coder disclosed twice, it is apparently very easy to hit,
and a review that documented only the implementer's instances of it would be misrepresenting where the
risk lives. The habit that catches it is cheap and I should have applied it first: **assert your fixture
changed something before asserting the checker noticed.**

---

## Round 7 — superseded by round 8, 2026-08-03 18:09Z

**Verdict: REJECTED — 1 MAJOR (R7-32), 1 MINOR (R7-33). Zero BLOCKING.**

Round 6's sign-off is superseded: arm `0203` is a new artifact, so the loop reopens. R6-31 is
**RESOLVED** and the fix is the right one — but duplicating a 56 KB patch created a new invariant that
nothing checks.

| Finding | Status |
|---|---|
| R6-31 MINOR | **RESOLVED** |
| R7-32 MAJOR | **NEW** — no check tying 0201 and 0203 together |
| R7-33 MINOR | **NEW** — "regenerate it" names a tool that is not in the repo |

State verified: 97/97 green, root dirs-only, `docs/TUNING.md` 499 lines, all **ten** patches pass the
blob gate and apply with `git am --3way`.

---

### R6-31 [MINOR] RESOLVED

Arm `0203-kgsl-timeline-sync-enabled.patch` implements fix (2), and I verified the divergence claim by
the strongest available method rather than by reading the patch: I applied 0201 and 0203 to two
independent pristine trees and diffed the results. The **only** differences across all five files:

```
2776,2794  the thorip comment block (rewritten for the on-variant)
2796c2796
<    if (debug_get_bool_option("THORIP_KGSL_TL", false) &&
>    if (debug_get_bool_option("THORIP_KGSL_TL", true) &&
```

Exactly one functional token. The claim holds. Arm B is now "install this zip" rather than "set a
property and hope", which removes the two explanations that a runtime knob could not distinguish.

The residual was propagated correctly and I checked both locations: `0203:102-103` and
`docs/TUNING.md:435-436` both state that 0203 removes explanations 1 and 2 but **not** 3, so
**"B equals A1" must be reported as inconclusive** between "the kernel probe failed" and "timelines do
not help". That is the right conclusion and it follows from the patch's own "if the kernel supports it"
caveat. Putting `DO NOT PROMOTE THIS ARM TOWARD patches/series` in the compiled comment — not just in
`series.arms` — is a good instinct, because the code is what survives being copied.

**The correction to my framing is right, and I was imprecise.** I called the `mesa_logi()` fix
"needs a toolchain". It needs a toolchain to *compile-verify*, not to establish availability, and the
coder checked availability to the same standard I demanded elsewhere. Verified:
`tu_common.h:42` is `#include "util/log.h"`, and `tu_knl_kgsl.cc` already calls `mesa_loge` at `:1235`
and `mesa_logw` at `:1821`. So the idiom needs no new include and is correct usage in that file.
Declining to add it anyway — on the grounds that "it is only a log line" is the same reasoning as "it
is only one boolean" was before R5-30 — is the right call, and putting the exact line, its location and
its two verified preconditions into 0203's NEXT STEP section converts the investigation into a
one-line application. That is better handover than adding it blind would have been.

---

### R7-32 [MAJOR] `patches/0201` + `patches/0203` — the paired build's validity precondition is unchecked, and nothing prevents the two 56 KB code surfaces from drifting

The whole argument for 0203 is that it is identical to 0201 except the compiled-in default. That
equality is what makes arm A1 versus arm B a measurement of *timelines* rather than of an unknown
mixture. Today it is true — I verified it. **Nothing in the repo checks it.**

`grep -rn "0201" tests/` and `grep -rn "0203" tests/` both return **nothing**. `SourceCodeArms`
(`test_series.py:250`) is generic over `02xx` and asserts per-arm discipline — `NOT COMPILE-TESTED`,
numbering, absence from the default series, property-name budgets — but never compares two arms to each
other. The `series.arms` warning and the in-code comment are prose, not invariants.

**Failure scenario, and it is not hypothetical.** Upstream MR !39751 is still under review, so the most
likely future edit to this repo is "the MR was revised; regenerate 0201". Whoever does that regenerates
one file. 0203 keeps the old 56 KB. The two arms now differ in the MR body *and* the default, so:

- A1 versus B measures the MR revision plus the sync path, attributed entirely to the sync path.
- The A0-versus-A1 control that R5-30 added does not catch it, because A0/A1 both come from 0201 —
  the drift is between A1 and B, which has no control.
- Nothing fails. The suite stays green, both patches still apply, both blob gates still pass, because
  each patch is internally consistent. This is the R1-5 defect class exactly — an artifact silently
  ceasing to mirror the thing it claims to mirror — and R1-5 was MAJOR.

The coder demonstrated this very failure mode this round, in a neighbouring artifact: an arm-B pointer
edit went into the patch file while the generator still produced the old text, so a regeneration would
have silently reverted it. That is the same class one level up, and it was caught by luck rather than by
a test.

**Why MAJOR and not MINOR.** Nothing is broken today and the fix is one test, which normally argues
MINOR. But this is the *third* appearance of unverified-equivalence in this review — R1-5 (profile
versus patches), R5-30 (gate-off versus stock), and now this — and the project's own remedy for the
first was a fidelity test. `ProfileFidelity` exists for the driconf profile; the equivalent does not
exist for the artifact pair whose equality carries the highest-risk measurement in the repo. Under
STATUS §6 this is a "missing measurement procedure" gap: the procedure is written, its precondition is
unverified.

**Required change — offline-viable, needs no Mesa tree.** Add a test that, for the pair
`(0201, 0203)`:

1. extracts each patch's diff body (from the first `diff --git`);
2. drops the `index <pre>..<post>` lines and every added line that is comment-only
   (`+` followed by optional whitespace and `*`, `/*` or `//`), plus `@@` headers whose only delta is
   the comment-block line count;
3. asserts the remaining added/removed line multisets are **equal except for exactly one line**, and
   that the differing pair is precisely
   `debug_get_bool_option("THORIP_KGSL_TL", false)` versus `…, true)`.

Fail with a message naming the drifted lines and saying "0203 must differ from 0201 only in the
compiled-in default; regenerate both from the same source." Extending it to a general
`PAIRED_ARMS = [("0201", "0203")]` table costs nothing and covers the next pair. If you would rather
not maintain a line-level comparison, the alternative that removes the invariant entirely is to delete
0203 and have `build.sh` synthesise the on-variant from 0201 with a documented one-token substitution
at build time — but a test is cheaper and I would take the test.

---

### R7-33 [MINOR] `config/thorip-eden.conf:103` — "Do not hand-edit: regenerate it" names a tool that is not in the repository

The header instructs the reader to regenerate rather than hand-edit, and this round's report describes
putting a change "into the generator" and regenerating both C arms from it. There is no generator in
`scripts/`, `scripts/lib/`, or anywhere else in the tree — the only scripts are `build.sh`,
`package.sh`, `validate-package.sh`, `ab-test.sh`, `elfcheck.py`, `gen_meta.py`, `patch_paths.py`,
`thorip.ps1` and the three `lib/*.sh`.

So the generator exists only in a working session, which means: the instruction cannot be followed by
anyone else; the "generator and artifact agree again" claim cannot be re-verified from the repo; and the
regeneration workflow that just fixed a drift bug is unavailable to the next contributor, who will
hand-edit — which is exactly what the comment forbids.

Mild, because `ProfileFidelity` *tests* the profile invariant, so drift is caught even when it cannot be
mechanically repaired; the reader is told the file drifted and fixes it by hand. It is the R6-31 class
again — an instruction with no available means — one level down in consequence.

**Required change.** Either commit the generator (`scripts/gen_profile.py`, plus whatever produces the
paired arm) and reference it by path in the header and in the `MESA_COMMIT` regeneration note, or change
the wording to describe the manual procedure and the test that enforces it, and drop the claim that a
generator is the source of truth. Committing it is better and would also give R7-32 a natural home: one
generator emitting both arms makes the drift structurally impossible rather than merely detected.

---

### Round-7 verifications

- All **ten** patches: every declared pre-image blob matches the real tree, all apply with
  `git am --3way`. Re-run from scratch because 0201 was regenerated this round.
- `SourceCodeArms` confirmed generic over `02xx` rather than naming arms — the right design, and the
  reason it does not cover R7-32.
- Size guard untouched; `docs/TUNING.md` at 499. Spot-checked what was trimmed from 513: §8's retelling
  of the 20-pair result, §5's caveat list, §4.1, §4.2b — all duplicative of patch headers or
  `INSTALL.md`. The measurement content (§3's reporting list, §3.6's eight positions, §4.3's property
  table, the arm index) is intact. Seventh consecutive time the rule pushed back and the content moved.
- The W2 near-miss is a genuinely good sign: a reflow put "over" and "25 ms" on different lines, the
  line-scoped exclusion stopped recognising the threshold, and the gate fired. Reflowing the prose
  rather than widening the exclusion is the correct response — the gate did its job on its author. The
  only remaining bare-number line is `8.3/16.6 ms`, which is 120 Hz/60 Hz frame-interval arithmetic and
  was already cleared in round 1.
- Root clean, no hook debris this round.

---

## Round 6 — superseded by round 7, 2026-08-03 17:56Z

**Verdict: ACCEPTED. Zero BLOCKING, zero MAJOR. One carried MINOR (R6-31).**

**Final sign-off (STATUS §6.4):** reviewer signs off at round 6 with zero BLOCKING and zero MAJOR
open, and one carried MINOR, **R6-31**, whose rationale for carrying is recorded below.

| Item | Status |
|---|---|
| R5-30 MAJOR | **RESOLVED** |
| R6-31 MINOR | **NEW — carried** |

### What this sign-off certifies, and what it does not

**Certifies:** the artifacts are internally consistent, the pins are real, the patches are real diffs
that apply to the pinned tree with every pre-image blob verified, every driconf option name and every
C symbol they reference exists upstream at that pin, the kill-switches are reachable by a documented
mechanism, and the repo contains no fabricated performance claim. 97 offline checks pass.

**Does not certify:** that thorip compiles, links, loads, renders correctly, or is faster than
upstream Turnip. **Nothing in this repository has ever been compiled or run.** The two C arms in
particular have never seen a compiler. E2-01 and E2-02 remain open and unratified, and there is still
no named AYN Thor Pro owner committed to the §3 protocol. Citing this sign-off as evidence that the
driver works, or that any arm helps, is a misuse of it.

---

### R5-30 [MAJOR] RESOLVED — and the coder found more than I did

All three required changes landed, and the enumeration is **complete**: I rebuilt the hunk map
mechanically (counting real `+`/`-` lines per hunk and flagging any hunk whose added lines never
mention `THORIP` or `kgsl_sync_impl_type`) and every ungated hunk is named in the header. Nothing is
missing.

| Ungated hunk | +/− | Named in header |
|---|---|---|
| `tu_knl_kgsl.cc` `@@ -1386,19 +1881,111 @@` `kgsl_bind_finalize` | +100/−8 | yes |
| `tu_knl_kgsl.cc` `@@ -1465,38 +2052,13 @@` profiling refactor | +5/−30 | yes |
| `tu_knl_kgsl.cc` `@@ -1544,7 +2106,6 @@` | +0/−1 | yes |
| `tu_knl_kgsl.cc` `@@ -1559,11 +2120,11 @@` | +3/−3 | yes |
| `tu_knl_kgsl.cc` `@@ -1613,42 +2174,8 @@` | +2/−36 | yes |
| `vk_semaphore.c` `@@ -47,7 +47,7 @@` | +1/−1 | yes, with the benign-at-this-pin proof |
| `kgsl_submitqueue_new` `@@ -58,21 +144,27 @@` | +13/−7 | yes, correctly split: timeline create gated, error-path restructure not |

Also confirmed: only **two** added lines in the entire 57 KB patch mention `THORIP_KGSL_TL`.

**The coder's structural finding is correct and is a stronger statement than mine, so it supersedes my
round-5 wording.** I verified it in the applied post-image rather than accepting it:
`kgsl_queue_submit()` at `tu_knl_kgsl.cc:2573` is now a bare dispatcher —

```c
   switch (queue->device->physical_device->kgsl_sync_impl_type) {
   case TU_KGSL_SYNC_IMPL_TYPE_SYNCOBJ:  return kgsl_queue_submit_syncobj(...);
   case TU_KGSL_SYNC_IMPL_TYPE_TIMELINE: return kgsl_queue_submit_timeline(...);
   }
```

with the original body relocated to `kgsl_queue_submit_syncobj()` at `:1981`. So a gate-off build does
not merely run *near* refactored code — the SYNCOBJ path **is** the rewritten function. My round-5
finding said the submit path was "restructured"; the accurate statement is that the arm's control path
was itself relocated, which is why the arm had no control at all.

One correction to my own round-5 numbers: I cited these hunks as "−38/+13" and "−42/+8", which are the
`@@` header *ranges* (context lines included). The coder's +5/−30 and +2/−36 are the actual changed-line
counts and are the more precise figures. Same hunks, better arithmetic.

Protocol fix verified: three arms with **A0 vs A1 named as THE CONTROL and ordered first**, and an
explicit stop rule — if A0 and A1 differ beyond route noise, that delta *is* the result, B is
uninterpretable, and the delta must not be attributed to the timeline path "which is not even selected
in either arm." KILL-SWITCH now states "It is NOT a full revert… The only way to get stock behaviour is
a build without the patch."

Non-overcorrection verified, and it matters: the header states there is "no evidence the refactor is
wrong… The defect being corrected is the earlier claim of certainty, not the code." It did not swing
from false confidence into implied breakage, which was the failure mode available here.

**On the removed inference — the coder's reasoning is right and generalises further than it claims.**
Deleting "A1 equals B means you forgot the option" is correct, because identical A1/B has at least
*four* explanations, not two: the option was never set; it was set but never reached the process
(zygote fork, or `setprop` after launch); the kernel's `kgsl_timeline_create_ioctl` probe failed so
SYNCOBJ was selected even with the option on; or timelines genuinely make no difference. Only the last
is a result. The patch's own arm-B caveat "if the kernel supports it" is what makes the third case
real. Replacing an inference with an instruction to verify was the right move.

### R6-31 [MINOR, NEW — carried] `patches/0201` HOW TO MEASURE — "verify by an independent means" names no available means

The header now says, correctly, that the MR adds no startup log line naming the selected sync path, and
instructs: *"Verify by an independent means before concluding either way."* No such means is given, and
I do not think one currently exists. `adb shell getprop debug.mesa.thorip.kgsl.tl` proves the property
is set, not that the driver read it — which is precisely the ambiguity being warned about.
`debug_get_bool_option()` prints nothing, and the driconf `ATTENTION: … overridden by environment`
message does not apply to it.

This is the R1-1 *class* — an instruction a user cannot execute — but a mild instance, so it does not
reopen the loop: the failure mode is an **inconclusive** result rather than a false one, and the header
is honest that the ambiguity exists rather than papering over it. That is why it is carried, not
blocking.

**Two fixes, either sufficient. The second needs no compiler and could be done today.**

1. *Preferred, needs a toolchain:* add one line at the selection site the thorip hunk already owns —
   `mesa_logi("thorip: kgsl sync impl = %s", ...)` — making the arm self-verifying at device init for
   effectively zero runtime cost. One extra line of never-compiled C is a good trade for removing a
   four-way ambiguity from the headline result.
2. *Available now, no new C:* ship arm B as a **paired build** with the compiled-in default flipped to
   `true` instead of relying on a runtime property. That deletes "did the option reach the process?"
   from the question entirely, needs a one-token change, and is exactly the mechanism PLAN §6.4(c)
   already designates as the fallback for knobs that cannot be trusted to reach an Android process —
   the same reasoning that made `--with=` the primary A/B mechanism for the driconf arms.

Recommend (2) now and (1) whenever someone with a toolchain next touches the arm.

### Round-6 verifications

- **97/97 green; root dirs-only.** No debris appeared during this round — consistent with the human
  having removed the global hooks block.
- **No root-file filtering was added.** `test_root_contains_no_stray_files` still collects *every*
  non-dir entry not starting with `.git` and fails on any of them; `os.path.getsize` is used only to
  classify the failure message as "REAL VIOLATION" versus "LIKELY ENVIRONMENT NOISE", never to filter.
  I checked this specifically because it is the one change I said in round 2 I would reject.
- **All nine patches re-verified from scratch**, because a reword touches patch files and that is
  exactly when a signed-off artifact silently corrupts: every path's pre-image blob matches the real
  tree, every patch applies with `git am --3way`, and the driconf XML remains valid in all nine cases.
- **Size guard untouched.** `test_files_stay_under_500_lines` still covers `config/*`,
  `docs/INSTALL.md` and `docs/TUNING.md` with no exemption; `docs/TUNING.md` is 499 lines. Spot-checking
  what was cut to get from 517: the removed text is restated citations and hazard paragraphs that
  appear verbatim in the corresponding patch headers, not measurement detail — §3's reporting list,
  §3.6's eight positions, §4.3's property table and the arm status index are all intact. Sixth
  consecutive time this rule pushed back and the content moved instead of the guard.
- **Both rulings recorded with counter-arguments intact.** TUNING.md §6 carries the B4 deferral
  *including* the part that argues against it — "B4 has the clearest mechanical path to lower sustained
  power… the deferral is about evidence, not merit… the moment `log_skip_gmem_ops` shows many unskipped
  redundant loads, B4 jumps ahead of both C arms." The new-file gate consequence is documented in both
  places a contributor would actually hit it: `scripts/patch_paths.py` ("TWO LAYERS, AND YOU NEED
  BOTH") and the `config/upstream-paths.txt` header.
- **Property-budget wording corrected** to the precise version: a truncated `vendor.` form does not by
  itself make an option unreachable, because `os_get_android_option()` falls through `debug.` →
  `vendor.` → unprefixed; requiring all three to fit is deliberately stricter than necessary.

### Closing note on the loop

Six rounds: 2 BLOCKING and 6 MAJOR raised and closed, one carried MINOR. Three times the coder
returned a finding **larger** than the one I filed — the arm-exclusion matrix in R1-22, the
scripted-replace diagnosis in R1-11, and the dispatcher restructure here. And six times a size or scope
rule pushed back and the content moved rather than the rule. Those are the two behaviours I would carry
out of this project, because neither is visible in the final artifact and both are what kept the review
converging.

---

## Round 5 — first C round, 2026-08-03 17:35Z

**Verdict: REJECTED — 1 MAJOR (R5-30). Zero BLOCKING.**

The human ratified E2-01 by asking for C arms, so this round reviews driver C for the first time. I
was harsher on the C than on the XML, as instructed, and I went looking specifically for a
BLOCKING-class compile break in 0201. **I did not find one.** What I found instead is a single
overclaim about what "default off" means, which is MAJOR because it invalidates the arm's A/B control.

| Item | Status |
|---|---|
| W3 backstop (blob gate) | **VERIFIED** — rejects confabulated paths, new-file confabulation, and tampered blobs |
| 0201 provenance | **VERIFIED** — byte-identical from two independent sources |
| 0201 symbol resolution | **VERIFIED** — 73/73 symbols, 13/13 kernel UAPI symbols present at the pin |
| 0201 kill-switch placement | **VERIFIED** — correct site, correct short-circuit order |
| 0201 "default off == unpatched" | **R5-30 MAJOR** — overclaimed |
| 0202 premise refutation | **VERIFIED** — B9's premise is genuinely refuted by the tree |
| 0202 defaults / types / property budget | **VERIFIED** |
| B4 deferral | **UPHELD** — see ruling |
| Seven data patches after `--full-index` regeneration | **VERIFIED** — all still apply and validate |

State verified independently: 97/97 green, root dirs-only, all nine patches pass the blob gate, apply
with `git am --3way` and leave the driconf XML valid. `patches/series` still empty.

---

### R5-30 [MAJOR] `patches/0201-kgsl-timeline-sync-mr39751.patch` — "applying this patch alone changes no behaviour" is false; part of the MR is ungated, so the A/B control arm is not a control

The KILL-SWITCH section states:

> Default is OFF: the option defaults to false, so **applying this patch alone changes no behaviour**.

and HOW TO MEASURE builds the protocol on it:

> A `--with=0201` with `THORIP_KGSL_TL` unset **(SYNCOBJ, upstream behaviour)**
> … with `THORIP_KGSL_TL` unset the build **must behave exactly like a build without this patch**, so
> an A/B where both arms measure identically is the expected result of forgetting to set the option

The gate controls **which sync implementation is selected**. It does not gate the MR's restructuring
of code that runs on every submit. From the hunk map, three hunks in `kgsl_queue_submit()` *delete*
existing lines rather than adding new ones:

| Hunk | Effect |
|---|---|
| `@@ -1465,38 +2052,13 @@` | removes 38 lines, adds 13 |
| `@@ -1613,42 +2174,8 @@` | removes 42 lines, adds 8 |
| `@@ -1544,7 +2106,6 @@` | removes 1 line |

Reading the first: the MR deletes the inline profiling-buffer allocation (`tu_suballoc_bo_alloc`, the
`kgsl_command_object` array construction, `profiling_buffer` memset) and replaces it with
`struct kgsl_profiling profiling = { 0 };` plus a call to the new `kgsl_profiling_alloc()` helper and
a `#if HAVE_PERFETTO tu_perfetto_begin_submit()`. None of that is behind `THORIP_KGSL_TL`. It executes
on every submit where `u_trace_submission_data` is non-NULL, in both arms.

So the accurate statement is: with the option off, the *sync implementation* stays SYNCOBJ, but the
submit path is **refactored code intended to be behaviourally equivalent, which has never been
compiled or run.** That is a materially weaker claim than "changes no behaviour", and it is the
load-bearing safety claim on the artifact the coder itself correctly identifies as the riskiest in the
repo.

**Concrete failure scenario.** A device owner runs the protocol as written. Two ways it misleads:

1. They see a real difference between stock and (0201 + option unset). The docs tell them this is
   impossible, so they attribute it to route noise or thermal drift and discard it — when it is
   evidence that the ungated refactor changed something.
2. They see identical results and the docs tell them the likely cause is "forgetting to set the
   option". That instruction is reasonable on its own, but combined with an equivalence claim that
   was never established it can convert a genuine null result into an assumed operator error.

Either way the arm has no valid control, which matters more here than anywhere else in the repo
because this is the patch most likely to be subtly wrong.

**Why MAJOR and not BLOCKING.** The arm is opt-in and never in `patches/series`, so no default build
contains it — the strongest form of kill-switch is intact. The gate does genuinely control the new
sync path, and I verified the short-circuit means the probe ioctl is not even issued when off. And
critically, I could not show the refactor is *not* equivalent — that is the MR's intent and it is under
upstream review. Asserting it is broken would be a finding I had not checked. What is wrong is the
claim of certainty, not necessarily the code.

**Required change.**
1. Reword KILL-SWITCH and HOW TO MEASURE: the option gates sync-implementation selection; it does not
   revert the patch. State that a 0201 build with the option off is *not* byte- or
   behaviour-identical to stock, and that equivalence is an assumption inherited from the MR.
2. Add a third arm to the protocol as an explicit equivalence check:
   **A0 = stock**, **A1 = `--with=0201`, option unset**, **B = `--with=0201`, option set**. A0 vs A1
   is the control that tests the refactor. If A0 and A1 differ, stop — the difference is the ungated
   refactor, not timelines, and nothing about B is interpretable.
3. Enumerate the ungated hunks in the VERIFIED-AGAINST-UPSTREAM block so the next reader does not
   have to derive them from the hunk map, including the `src/vulkan/runtime/vk_semaphore.c` change
   (see below).

**On `vk_semaphore.c` specifically — I checked this and it is benign, which is worth recording so
nobody re-raises it.** That hunk is unconditional and lands in *shared* Vulkan runtime code:

```c
-   if (type->export_sync_file && semaphore_type == VK_SEMAPHORE_TYPE_BINARY)
+   if (type->import_sync_file && semaphore_type == VK_SEMAPHORE_TYPE_BINARY)
```

My first read was that this could change advertised external-semaphore import capability with the gate
off. It cannot, at this pin: `vk_kgsl_sync_type` (`tu_knl_kgsl.cc:1252-1270`) sets **both**
`.import_sync_file` and `.export_sync_file`, so `handle_types` is identical either way. It is an
upstream correctness fix that becomes load-bearing only for the new timeline sync type. Still name it
in the patch, because a reader auditing "does the gate cover everything the MR touches?" needs the
answer to be written down rather than rediscovered.

---

### Ruling on B4, as requested: deferral UPHELD

The coder invited a challenge. I am not taking it — deferring B4 is correct discipline, not avoidance,
and I would have filed a finding if it had been implemented.

Reasons, in order of weight:

1. **PLAN B4(a) makes measurement the first step, and that step has not been run.**
   `TU_DEBUG=log_skip_gmem_ops` already reports how many GMEM load/store ops upstream skips. Nobody
   has run it, so there is no evidence that a redundant case exists on a740 at all. Writing a skip
   now would be optimising a quantity whose value is unknown and might be zero.
2. **The failure mode is the worst class available.** A wrongly skipped tile load produces stale or
   garbage framebuffer content — the flicker/rainbow artefact class — and it is scene-specific, so it
   can pass an eight-position screenshot set and still be wrong in the Depths at night in rain.
   Round 1's R1-5 and the whole 0105 treatment exist because this project takes visual-corruption
   risk seriously; B4 is the same risk with less upstream support, since unlike
   `disable_conservative_lrz` there is no upstream-sanctioned lever to flip.
3. **It cannot be compiled here.** A hand-written skip in `tu_pass.cc`/`tu_clear_blit.cc` would be
   novel C in the most correctness-sensitive path in the driver, unbuildable and untestable on this
   host. 0201 is already carrying the "46 KiB of never-compiled C" risk; adding a second,
   *self-authored* never-compiled change in the corruption-prone path would compound it for no
   measured reason.
4. **The bandwidth upside is real but not forfeited.** Deferring is not dropping. TUNING.md §6 records
   the condition for unblocking it, and the unblocking evidence is one `TU_DEBUG` run that any device
   owner can do in ten minutes. That is the right sequencing: cheap measurement gates expensive risk.

The honest counter-argument, stated so the record is not one-sided: B4 is the item with the clearest
*mechanical* path to lower sustained power, because less tile traffic is unambiguously less DRAM
energy, and this project's stated metric is sustained performance. If a device owner ever appears and
`log_skip_gmem_ops` shows a large number of *unskipped* redundant loads, B4 should jump the queue
ahead of both C arms. It should be first in line the moment evidence exists — and last in line until
then.

---

### Round-5 verifications worth recording

**W3 backstop — verified adversarially, including the case the coordinator flagged.** I built my own
adversarial patches rather than trusting the demonstration:

| Adversarial input | Result |
|---|---|
| Modifies confabulated `src/freedreno/vulkan/tu_tiling_heuristic.cc` | **REJECTED** by the offline manifest-membership test |
| *Adds* confabulated new file `src/freedreno/vulkan/tu_thorip_magic.cc` | **REJECTED** — the membership test has no new-file exemption |
| Genuine 0201 | all five declared blobs match the real tree |
| 0201 with one blob altered by one hex digit | **REJECTED on exactly that path**, others pass |

The new-file case is the one worth calling out, because `build.sh`'s blob gate alone would let it
through — a new file legitimately does not exist upstream, so `want = NEW` passes by construction. It
is the *offline* membership test that closes it, since every `+++ b/` path must appear in
`config/upstream-paths.txt` with no exemption. Two layers, and the hole is covered by the second. A
consequence worth stating plainly: **new files cannot be added at all without regenerating the
manifest**, which is a deliberate and correct conservative stance.

**0201 provenance — verified from both sources independently.** I fetched the GitLab MR `.diff` and
`whitebelyash/AdrenoToolsDrivers/patches/39751.diff` myself: both 46549 bytes, both
sha256 `fff9242769d79fdad8633e8d9436d2f96ec3828641bdd009a33fde1a5e8d64f2`, `cmp` reports identical.
The "4 of 5 blobs differ from our pin" claim is also confirmed — the raw MR declares
`tu_common.h` pre-image `afb180794a36…` where our pin holds `bf5c503dc557…`, which is exactly why
shipping the regenerated patch rather than the raw MR diff is right.

**0201 symbol resolution — the check that would have produced a BLOCKING finding.** I built a real
mini-tree of the five target files at the pin, confirmed all five declared pre-image blobs match,
applied the patch, and then checked the post-image: **73 `kgsl_*`/`vk_kgsl_*` symbols referenced, 0
with no definition or declaration.** `struct kgsl_profiling`, `kgsl_sync_impl_type` and
`dummy_timeline_id` are all defined by the MR's own hunks. `util/u_debug.h` is included at
`tu_knl_kgsl.cc:22` exactly as claimed. Kernel UAPI: all 13 timeline symbols the MR uses
(`kgsl_timeline_val/wait/signal/fence_get/create`, six `IOCTL_KGSL_TIMELINE_*`,
`KGSL_TIMELINE_WAIT_ANY/ALL`) are present in `src/freedreno/vulkan/msm_kgsl.h` at the pin, and
`kgsl_timeline_val` has exactly the `.seqno`/`.timeline` fields the MR writes.
`tu_perfetto_begin_submit`/`_end_submit` both exist in `tu_perfetto.h`, and `perfetto` defaults to
`false` and is not passed by `build.sh`, so those calls are preprocessed out regardless. **This does
not mean 0201 compiles** — I have not checked header include order, C++ overload resolution, or
struct-field usage across headers, and no compiler has run. It does mean the specific failure I was
hunting, a renamed symbol or moved struct field, is not present.

**Kill-switch name budgets — recomputed independently, all three arms correct.**

| Option | mapped key | `debug.` | `vendor.` | verdict |
|---|---|---|---|---|
| `THORIP_KGSL_TL` | `mesa.thorip.kgsl.tl` (19) | 25 | 26 | all forms fit |
| `THORIP_AT_SMALL_RP` | `mesa.thorip.at.small.rp` (23) | 29 | 30 | all forms fit |
| `THORIP_AT_BIG_GMEM` | `mesa.thorip.at.big.gmem` (23) | 29 | 30 | all forms fit |

The rejected `THORIP_KGSL_TIMELINE` would be 25 → `debug.` 31 (fits) / `vendor.` 32 (truncated), so
naming against the budget was the right instinct. One precision note: a truncated `vendor.` form is
not fatal on its own, because `os_get_android_option()` tries `debug.`, `vendor.`, then unprefixed, and
a failed lookup simply falls through. Requiring all three forms to fit is *stricter than functionally
necessary* — which is fine and I would keep it, but the patch should say "so that every property form
works" rather than implying the option would be unreachable.

**0202 — premise refutation verified, and it is correct.** At the pin, `tu_autotune.cc:1812-1816`:

```c
bool ignore_small_rp = !config.test(mod_flag::TUNE_SMALL) && rp_state->drawcall_count < 5 && ...
if (!enabled || simultaneous_use || ignore_small_rp)
   return default_mode;
```

with `TUNE_SMALL = BIT(2), /* Try tuning all RPs with <= 5 draws, ignored by default. */` and
`BIG_GMEM = BIT(1), /* All RPs with >= 10 draws use GMEM. */` at `:108-109`. So upstream genuinely
does skip the autotuner — and therefore the `ZPASS_DONE` instrumentation — for renderpasses under 5
draws by default. PLAN B9's premise is refuted by the tree, exactly as claimed, and declining to add a
second bounding mechanism is correct W8 discipline (the third such refutation after B2 and B6).
Defaults are `5` and `10`, identical to upstream's constants, so an unconfigured build is inert.

**0202's type reasoning is right, and I checked it because a signedness bug is exactly what to look
for here.** `debug_get_num_option` is declared `int64_t debug_get_num_option(const char *, int64_t)`
(`u_debug.h:374-375`) and `drawcall_count` is `uint32_t` (`tu_cmd_buffer.h:329`). Comparing
`uint32_t < int64_t` promotes the `uint32_t` to `int64_t` — which can represent every `uint32_t` value
— so the comparison stays signed and cannot wrap. Using `int64_t` (matching the return type) is the
correct choice; `int` would risk truncation on a large value and `uint32_t` would have made a negative
threshold wrap to a huge positive one. Function-local `static const` is also right, both for the
per-renderpass call frequency and because C++11 guarantees thread-safe initialisation.

**Honesty markers and no fabricated magnitudes.** Both C arms carry `NOT COMPILE-TESTED` and "never
been compiled" in their own RISK sections rather than reusing data-patch wording, and TUNING.md's
results index says "build it first — never compiled" against both. A magnitude grep over the new
headers and TUNING.md found nothing but character counts, byte sizes and the MR sha256.

**Seven data patches re-verified after the `--full-index` regeneration.** A regeneration is exactly
when silent corruption enters an already-signed-off artifact, so I re-ran the full check rather than
assuming: all seven pass the blob gate, apply with `git am --3way`, and leave the driconf XML valid
(0101 → 12 application / 9 engine; 0102–0106 → 10/8; 0107 → 12/7; 0201 and 0202 leave the conf at the
unpatched 9/7, correctly, since neither touches it).

**E5-01 is still live, and I triggered it myself.** A zero-byte file named `offline` appeared in the
root mid-round and turned the suite red. Cause: my own shell `echo` contained `-> offline`, and the
hook piped that text through `cmd.exe`, where `>` is a redirect. I deleted it and the suite returned
to 97/97. Recording it because it is a clean demonstration that the E5-01 hook fault is real,
external, and independent of the coder — it fires on ordinary tool text from any agent, including the
reviewer.

---

## Round 4 — final, 2026-08-03 17:10Z

**Verdict: ACCEPTED. Zero BLOCKING, zero MAJOR, zero carried MINOR/NIT.**

**Final sign-off (STATUS §6.4):** reviewer signs off at round 4 with **no open findings of any
severity** and no carried MINOR/NIT. The review loop is closed. R3-29 was closed by the coder rather
than carried.

The sign-off scope statement in round 3 stands verbatim and is not weakened by this round: nothing
here has been compiled, loaded or run; this is a sign-off on artifact quality and honesty, not on the
product; E2-01 and E2-02 remain open and are the human's to decide.

### R3-29 [MINOR] RESOLVED

The hedge exemption is now **positional** — `_hedged_before()` (`tests/run_tests.py:282-291`) searches
only `line[:match_start]`, so a hedge counts only where it can actually modify the claim — and matched
on **word boundaries** via a compiled regex rather than as substrings.

Verified by injecting each string into `docs/TUNING.md` one at a time and observing the suite:

| String | Result |
|---|---|
| `Arm 0104 is faster, and it does not regress battery.` | **CAUGHT** |
| `Arm 0105 reduces stutter if you enable it.` | **CAUGHT** |
| `This runs faster than upstream; we never measured otherwise.` | **CAUGHT** |
| `Arm 0106 improves performance, though that is not a magnitude claim.` | **CAUGHT** |
| `Note: arm 0104 is faster.` | **CAUGHT** (the substring hole, closed) |
| `Nothing here claims thorip is faster than upstream Turnip.` | ALLOWED |
| `This may reduce stutter; magnitude not predicted.` | ALLOWED |
| `STATUS W2 forbids saying a build is faster without measuring it.` | ALLOWED |

All four of my round-3 escapes are caught, the substring case I had not thought of is caught, and the
repo's own honest prose still passes. File restored; 89/89 green.

### Correction to the reviewer: my suggested fix was wrong in one respect

I recommended dropping `"not "`, `"never"`, `"claim"` and `"if "` from the hedge list. That was
wrong, and the coder was right to reject it. `docs/INSTALL.md` is in `OWNED`, and its line 9 reads

> Nothing here claims thorip is faster than upstream Turnip.

which is a **denial** of the claim, not the claim. Dropping the negations would have made the D7 gate
fail on the repo's most important honesty statement — and a gate that fails on its own correct prose
gets disabled by the next agent, which is worse than the leak I was trying to close. Position does
the work; with position established the word list can afford to be generous, because a negation
*before* a comparative is a legitimate hedge and *after* it does nothing. That sentence is now in
`must_allow` with a comment recording that it forced the design, which is the right place for it.

The second correction is also right and I had missed it: substring matching on the hedge list would
have let `"not"` inside `"Note"` excuse a real claim, so the word-boundary regex is load-bearing, not
tidiness. My proposed fix would have inherited that hole.

Recording both because a reviewer who only ever corrects the implementer, and never gets corrected on
the record, is not being audited.

### Accepted limitation, not a finding

A hedge leading a *different* clause still shields a trailing claim. Verified:

```
It is not known whether 0104 helps, but arm 0105 is faster.   -> ALLOWED
```

This is inherent to any line-scoped heuristic without clause parsing, it requires deliberate
construction rather than motivated drafting, and full clause analysis is not worth the complexity in a
backstop whose primary controls are PM audit and reviewer grep. Recorded as a known limit of the
approach so nobody mistakes the gate for a proof. **Not** a finding, and it does not reopen the loop.

### Final state verified at this snapshot

89 offline checks green; repo root contains only `config docs patches scripts tests` + `.claude`;
seven patches (0101–0107), numbering gapless, every one applying to a reconstructed pristine checkout
of `5db7111ffb9f932815baf7b299cd4db772e6d301` with `git am --3way`, every one validating against the
real `tu_drirc_gen.py`, every one touching exactly one path and containing zero lines of C.

---

## Round 3 — re-verification and sign-off, 2026-08-03 17:01Z

**Verdict: ACCEPTED.** Zero BLOCKING, zero MAJOR open. Per STATUS §6.4 the review loop terminates.

**Sign-off (STATUS §6.4):** reviewer signs off at round 3 with one carried MINOR, **R3-29**, and no
BLOCKING or MAJOR findings open.

| Finding | Status |
|---|---|
| R1-11 MINOR | **RESOLVED** |
| R2-28 MAJOR | **RESOLVED** |
| R3-29 MINOR | **NEW — carried**, rationale below |

### What sign-off does and does not mean

It means: I could not find a further defect in the artifacts at the severity that blocks the loop,
and every claim in the coder's three responses that I was able to check independently was true.

It does **not** mean thorip works. Nothing in this repo has been compiled, loaded, or run. It does
not mean any arm helps, or that any arm reaches the device at all. D1 (one-command build) is verified
only to the point of argument-handling, patch application, packaging and validation — the compile
step is unexercised. E2-01 (the fork contains zero lines of driver code and the default build is
byte-identical to upstream) and E2-02 (every profile arm may be inert on the device) remain open,
unratified, and are the human's to decide, not mine. My sign-off is on *artifact quality and
honesty*, not on the product. Anyone who cites this line as evidence that thorip is faster than
upstream Turnip is misusing it, and §"The question the project must answer" below still stands
unchanged.

### R1-11 [MINOR] RESOLVED

`INDICATIVE_PATTERNS` exists (`tests/run_tests.py:232-242`, nine patterns) with a `HEDGES` list and
`test_indicative_patterns_actually_fire`. Verified by reproducing my own round-2 experiment: appending
`Arm 0104 reduces stutter and is faster on a740.` to `docs/TUNING.md` now yields

```
FAILED (failures=1)
AssertionError: docs/TUNING.md:495 states 'is faster' in the indicative mood, with no hedge on the
line. STATUS W2 forbids comparative language asserted as fact
```

File restored, 89/89 green. The self-test means an empty or broken pattern list now fails loudly, so
this half cannot silently regress again — which was the point of asking for it.

The diagnosis of the original miss is worth recording: a scripted string replace whose search text
did not match reported success and changed nothing, and the result was reported without
re-verification. The corrective behaviour this round — direct edit, then reproduce the reviewer's
test — is the right one.

### R2-28 [MAJOR] RESOLVED

The split is correctly implemented, and I verified it by parsing the patched XML rather than by
grepping the patch, because a naive grep counts the attribute names appearing in the header prose (my
first attempt reported 1 for 0101 and 5 for 0107 for exactly that reason — the coder's counts were
right and mine were wrong):

| Arm | real exec attributes on `<application>` | `check_driconf` warnings |
|---|---|---|
| 0101 | **0** (`CONTROL` + 2 name-match + 2 engine blocks) | 0 |
| 0107 | **2** (`executable_regexp`, `executable`) + its own `.*` CONTROL | 2 |

0101 is now zero-added-fault-risk by construction — every field it matches on is NULL-normalised at
`xmlconfig.c:1352`/`:1354` and heavily exercised upstream. 0107 carries the hazard in isolation, with
its own CONTROL so a null result stays interpretable, ordered last, listed under `probe` in
`series.arms` with the run-order dependency written into the file, and documenting that a crash on
launch *is* the result. All seven patches apply to a reconstructed pristine checkout with
`git am --3way` and the patched XML validates against the real `tu_drirc_gen.py` in every case; every
patch still touches exactly one path and contains no C.

### R3-29 [MINOR, NEW — carried] `tests/run_tests.py:245-249,309` — the hedge exemption is a line-wide substring scan over common English words, so the likeliest violation form escapes

`HEDGES` is checked as `any(h in low for h in self.HEDGES)` against the whole lowercased line, and it
includes `"not "`, `"if "`, `"never"` and `"claim"`. Any line containing one of those anywhere is
exempted entirely, whether or not the hedge modifies the claim.

Tested adversarially — four of five shielded fabrications escape a green suite:

| String appended to `docs/TUNING.md` | Result |
|---|---|
| `Arm 0104 is faster, and it does not regress battery.` | **ESCAPED** |
| `Arm 0105 reduces stutter if you enable it.` | **ESCAPED** |
| `This runs faster than upstream; we never measured otherwise.` | **ESCAPED** |
| `Arm 0106 improves performance, though that is not a magnitude claim.` | **ESCAPED** |
| `Arm 0103 feels smoother in the Depths.` | CAUGHT |

The concern is not theoretical: the escaping forms are *more* likely than the caught one, because an
author committing a W2 violation under motivated reasoning naturally writes the disclaimer in the
same sentence — "X is faster, though we did not measure magnitude" is the archetypal case, and it is
exempt.

**Rationale for carrying it rather than blocking.** This is a backstop, not the primary control:
STATUS W2 is enforced by PM audit across the repo and by reviewer grep, and I re-grepped the
coder-owned files this round and found no live violation. The gate went from catching nothing to
catching the canonical forms, which is the delivered value of R1-11. Refining the exemption is a
polish task, not a correctness one.

**Suggested fix when convenient.** Scope the hedge to the claim rather than the line: check only the
text preceding the match (or within a clause boundary — split on `;`, `—`, `, though`, `, and`), and
drop `"not "`, `"never"`, `"claim"` and `"if "` in favour of that scoping. Add the four escaping
strings above to `test_indicative_patterns_actually_fire`'s `must_catch` list so the fix is pinned.

### Round-3 verifications

- 89/89 green; repo root contains only `config docs patches scripts tests` + `.claude`.
- All **seven** patches apply and validate; patch numbering 0101–0107 gapless.
- `docs/TUNING.md` is 493 lines and `test_files_stay_under_500_lines`
  (`tests/run_tests.py:186-190`) still covers `docs/TUNING.md` — the guard was not edited to
  accommodate the file. That is the third time in this review a size or scope rule pushed back and
  the content changed rather than the rule; the two earlier instances were `config/upstream-paths.txt`
  (R1-24) and `ALLOWED_DIRS` (R1-23). Condensing §2's citations and collapsing §7's nine prose
  subsections into an index table is the right trade — the per-arm rationale it duplicated lives in
  the patch headers, which is the artifact a device owner actually reads.
- The `blake3` observation and the sharper NULL-likelihood phrasing were both propagated as stated.

---

## Round 2 — re-verification, 2026-08-03 16:47Z

**Verdict: REJECTED (1 MAJOR, 1 MINOR open). Zero BLOCKING — both cleared.**

| Round 1 finding | Round 2 status |
|---|---|
| R1-1 BLOCKING | **RESOLVED** |
| R1-2 BLOCKING | **RESOLVED** (green once observed; recurrence is E5-01, human-owned) |
| R1-3 MAJOR | **RESOLVED**, but the fix introduces **R2-28 (MAJOR, new)** |
| R1-4, R1-5, R1-6, R1-23 MAJOR | **RESOLVED** |
| R1-7 … R1-10, R1-12 … R1-16, R1-24 MINOR | **RESOLVED** |
| R1-11 MINOR | **STILL OPEN** — half delivered; see below |
| R1-17 … R1-21 NIT | **RESOLVED** |
| R1-22, R1-25, R1-26, R1-27 | acknowledged, closed |

State verified independently at this snapshot: `python tests/run_tests.py` → **84 tests, OK**; repo
root contains **only** `config docs patches scripts tests` + `.claude`; all **six** patches apply to
a reconstructed pristine checkout with `git am --3way` and the patched XML validates against the
real `tu_drirc_gen.py` in every case; every patch touches exactly one path,
`src/freedreno/vulkan/00-turnip-defaults.conf` — still zero lines of C.

### R1-11 [MINOR] STILL OPEN — the vacuous-skip half is fixed, the indicative-mood half is not in the repo

`test_owned_docs_all_exist` exists and `test_no_performance_claims` now asserts existence instead of
skipping (`tests/run_tests.py:221-242`). That half is **RESOLVED**.

The reported indicative-mood patterns are **absent**. `CLAIM_PATTERNS` (`tests/run_tests.py:212-219`)
is byte-identical to round 1 — the same six number+unit+verb regexes. `grep -rn` across all of
`tests/` for `smoother`, `reduces stutter`, `less stutter`, `improves perf`, `was faster`,
`were faster` and `(?<!` returns **no matches**, and the only pattern containers in `tests/` are
`CLAIM_PATTERNS` and `test_series.FABRICATION_RE`.

Proven empirically rather than argued: I appended

```
Arm 0104 reduces stutter and is faster on a740.
```

to `docs/TUNING.md` — a textbook STATUS W2 violation, indicative mood, comparative, unmeasured — and
the suite reported **84 tests, OK**. I then restored the file and re-confirmed 84/84.

I assume an edit that did not land rather than a misreport, since every other claim in the round-2
response checked out. **Required change:** add the patterns as described, and add a self-test that
feeds a known-bad string through the compiled patterns and asserts they fire, so this half of the
gate cannot silently regress again.

### R2-28 [MAJOR] `patches/0101-eden-driconf-probe-match-key.patch` — the fault-risking exec probes are welded to the zero-risk control probe, and the one-arm rule makes them inseparable

**Ruling on the disclosed hazard, since the coder asked for one: keep the exec blocks, but not in
0101.**

First, credit: the hazard report is accurate in every particular, and I verified it rather than
taking it. `xmlconfig.c:1356` assigns `userData.execName = execname;` with no `? :` fallback, in
contrast to `:1352`/`:1354` which normalise `applicationName`/`engineName` to `""`.
`parseAppAttr:773` calls `strcmp(exec, data->execName)` and `:779` calls
`regexec(&re, data->execName, ...)`, both unguarded. `util_get_process_name()` can return `NULL`
(`u_process.c`: `strdup(getprogname())` on the `DETECT_OS_ANDROID` arm). Upstream's
`00-turnip-defaults.conf` uses neither attribute anywhere, so there is indeed no precedent
establishing the path safe. Disclosing a risk that argues against your own implementation of my
preferred fix is exactly right.

I am **not** rating the NULL deref itself MAJOR. It is correctly analysed, disclosed, mitigated and
documented, and the likelihood is low — bionic initialises `__progname` from `argv[0]`
unconditionally, so the only remaining NULL path is `strdup()` under OOM.

What I am rating MAJOR is the **coupling**. All five probe blocks now live in one patch, and
`build.sh` correctly permits only one arm per build. Therefore a device owner cannot obtain the safe
half alone. The consequences:

1. **A tail-risk fault destroys the result it was bundled with.** If `execName` is `NULL`, Eden
   faults at `vkCreateInstance` and the user learns nothing — including nothing from the `.*`
   CONTROL block, which carries the single most valuable bit in the project ("did static driconf
   reach the driver at all?") at *zero* risk.
2. **The failure is misattributed.** A crash on launch reads as "thorip is broken", not "the
   `executable=` key is unusable on this device". The user's next action is to abandon the driver,
   not to file the diagnostic.
3. **The risk is carried on every probe run for an outcome only one branch needs.** `executable=`
   only becomes interesting in exactly one case: CONTROL fired but no name regex matched. In every
   other outcome the exec blocks were never needed, yet they were loaded.
4. `scripts/ab-test.sh:191` states this probe "GATES arms 0102-0106". A gating diagnostic should be
   the least fragile artifact in the repo; it is currently the only one with a crash-on-launch path.

**Required change.** Split the probe:

- **0101** keeps the `.*` CONTROL, the two `application_name_match` blocks and the two `<engine>`
  blocks. Zero added fault risk — every field it touches is `""`-normalised and heavily exercised
  upstream. This is the arm that gates the others and it must be safe.
- **0107** (new) carries its own `.*` CONTROL — it needs one to stay interpretable — plus
  `executable_regexp` and `executable`, still ordered last so a real exec match wins. Documented as
  "run only if 0101 reports `CONTROL-only`", carrying the NULL hazard, the
  `MESA_DRICONF_EXECUTABLE_OVERRIDE` mitigation, and an explicit note that a crash on launch is
  itself the result (it proves `execName` was `NULL`).

This costs one extra build only in the branch that actually needs exec probing, and the one-arm rule
already forced two builds for two arms, so nothing is lost. If you prefer option (a) alone — drop
the exec blocks and keep only the demoted heading and the `WARN` — that also closes R2-28; I judge
the split strictly better because it still buys the data. Either resolves it; do not leave them
coupled.

One free observation, not a finding: `blake3` is a third match key upstream supports
(`parseAppAttr:767`), and it is useless here — it hashes `util_get_process_exec_path()`
(`/proc/self/exe`), which for every zygote-forked Android app is the same `app_process` binary. Worth
one line in the match-key section so nobody investigates it later. It also retroactively justifies
your R1-18 answer: `parseAppAttr` really does handle `blake3` while the DTD does not list it, so the
checker being laxer there is correct, not sloppy.

### Round-2 verifications worth recording

- **R1-24** is the strongest fix in the round, and I tried hard to break it. I fetched the full
  recursive tree at the pinned SHA (12,813 blobs, untruncated) and cross-checked every entry in
  `config/upstream-paths.txt`: **491 paths, zero that do not exist upstream**, complete coverage of
  the top level of all three claimed directories (76/76, 29/29, 231/231) plus subdirectories, and the
  recorded `MESA_COMMIT` matches `BASELINE.env`. A vendored manifest of confabulated paths would have
  been a W3 disaster; this one is clean. Keeping it to exactly 500 lines by narrowing scope rather
  than exempting `config/*` from the size test was the right call and the right instinct.
- **R1-5** verified arithmetically, not on report: `config/thorip-eden.conf` parses as 10
  application / 7 engine / 19 option, and my independently measured per-patch deltas sum to exactly
  that (apps 5+1+1+1+1+1; engines 2+1+1+1+1+1; options 7+2+2+2+2+4). Generating the file from the
  patches instead of hand-syncing it removes the drift class rather than the drift instance.
- **R1-1** verified by exhaustive grep: no `setprop <key> ""` survives as an *instruction* anywhere.
  The three remaining textual occurrences are all refutations — `patches/0101:53` quotes it under
  "the previous version of this patch was wrong to claim it could", `docs/TUNING.md:303` labels it a
  live defect, and `docs/REVIEW.md:57` is this file.
- **R1-4** verified structurally: `assert_series_files` at `build.sh:140` precedes
  `log "checking prerequisites"` at `:145`, and `:266` uses `series_text="$(read_series)"`. That the
  new test initially failed because `build.sh` died on missing `meson` first — and that this is what
  drove moving the assert earlier — is the test doing its job.
- **R1-23** verified: `ALLOWED_DIRS` is now exactly the brief's six plus `.claude`/`.git`, `out/` is
  gone from the root, and `OUT_ROOT`/`WORK_ROOT` default to repo siblings.
- **R1-17** verified by running `--help`: no `set -euo pipefail`, no source line.

### Note on process

The round-2 response is the reason this review is converging instead of grinding. Two BLOCKING
findings cleared in one round, several fixes made structural rather than local (R1-5, R1-24), one
weakness volunteered that argues against the responder's own change (R2-28's hazard), and one
instance of declining to edit a guard to accommodate an oversized file. The single defect in the
round is R1-11's missing half — which is exactly what re-verification by number exists to catch, and
why I do not mark findings RESOLVED on report.

---

# Round 1 — original review

Owner: **reviewer**. Authority: `docs/PROJECT_BRIEF.md` on facts, `docs/STATUS.md` on process.
Format per STATUS §6.1: `R<round>-<n> [SEVERITY] <file:line> — problem — required change`.

**Snapshot reviewed: 2026-08-03 12:14 local.** The repo was being edited *during* this review
(`patches/0101` rewritten 12:09:27, `docs/TUNING.md` 12:10:11, `scripts/ab-test.sh` 12:10:37,
`config/thorip-eden.conf` 12:10:48, `scripts/build.sh` 12:02:57). Every finding below was
re-verified against the 12:14 snapshot. Two defects I had written up against earlier snapshots
(the per-group arm-exclusion hole; the `0104 + 0105` note in `TUNING.md` §7) were fixed mid-review
and are recorded as R1-22 rather than as open findings.

A coder self-report (SR-1…SR-4 plus two self-offered targets) arrived after the first pass. It is
logged as R1-22 through R1-27. Nothing in it was accepted on report: every claim was re-checked
against the pinned tree, and the two self-offered weaknesses were confirmed as R1-23 and R1-24.

---

## Verdict

**REJECTED.**

| Severity | Count | Numbers |
|---|---|---|
| BLOCKING | 2 | R1-1, R1-2 |
| MAJOR | 5 | R1-3 … R1-6, R1-23 |
| MINOR | 11 | R1-7 … R1-16, R1-24 |
| NIT | 5 | R1-17 … R1-21 |
| (verified RESOLVED / CONFIRMED) | 4 | R1-22, R1-25, R1-26, R1-27 |

Per STATUS §6.4 the loop cannot terminate: 2 BLOCKING and 5 MAJOR are open. D6 is not signed off,
and D8's root check is red.

R1-23 through R1-27 arise from the coder's self-report (SR-1…SR-4 plus two self-offered targets),
received after the first pass. Every one was verified independently against the pinned tree, not
accepted on report, per STATUS §7's process ruling. SR-1 is R1-22; SR-2/3/4 are R1-25/26/27, all
confirmed; the two self-offered targets are R1-23 (MAJOR) and R1-24 (MINOR) — both real, and the
coder was right to name them.

Read the verdict correctly, because the shape of it matters. I attacked the upstream claims hardest
and they largely **survived** — the pin, the anchor blob, the NDK and Docker digests, the five
patches' applicability, every driconf option name, the `tu_device.cc` line number, the
`os_get_android_option()` mechanism, all nine rows of the `PROP_NAME_MAX` table, and every meson
flag name and value are independently confirmed correct (see *What is actually good*). The
rejection rests on a small number of specific, checkable defects, one of which silently disables
the A/B protocol's documented escape hatch.

---

## Findings

### R1-1 [BLOCKING] `patches/0101-eden-driconf-probe-match-key.patch:68` — the documented Android kill-switch for arm 0101 is a verified no-op

The patch instructs:

```
    Android prop   setprop debug.mesa.force.vk.devicename ""
  Setting it to the empty string restores the real device name, because
  tu_device.cc only substitutes when strlen() > 0.
```

That command cannot work. In `src/util/os_misc.c` at the pinned SHA:

```c
      len = __system_property_get(full_key, os_android_option_value);
      if (len > 0)
         return os_android_option_value;
```

A property whose value is the empty string returns `len == 0`, so all three prefix attempts fail
and `os_get_android_option()` returns `NULL`. `os_get_option()` therefore returns `NULL`, and in
`src/util/xmlconfig.c:parseOptConfAttr()` the `else if (os_get_option(...))` branch is **not**
taken — so the driconf value is applied normally and the probe marker stays in place.

**Failure scenario.** A device owner installs `--with=0101`, sees `thorip-probe-CONTROL-only` (or
any marker), wants the real GPU name back without reinstalling a driver, runs the command exactly
as written, restarts Eden, and the name is unchanged. They now believe either that the property
mechanism does not work at all, or that the driver ignores its own kill-switch. The next
conclusion is that `docs/TUNING.md` §4.3 — the table every other arm's kill-switch depends on — is
untrustworthy. One bad command discredits the whole property path.

This is exactly the class the brief singles out: the repo instructs a user to set a property that
is silently inert. Note it is *not* a length/truncation error — `debug.mesa.force.vk.devicename` is
30 characters and fits, as the patch correctly says. The gap is that the coder's framing of §4.3 as
"length arithmetic" caused it to miss that `len > 0` also gates *content*, not just name length.

**Required change.** Replace the empty-string form with a non-empty restore value, e.g.
`setprop debug.mesa.force.vk.devicename "Adreno (TM) 740"`, and state explicitly in
`docs/TUNING.md` §4.3 that an **empty property value is indistinguishable from unset** for every
option in the table — which also means "set it to empty to get upstream behaviour" is never a valid
property-path instruction anywhere in this repo. The bare env-var form (`force_vk_devicename=`) is
fine and should be kept, because `getenv()` returns a non-NULL empty string; say why the two
differ.

**How I confirmed it.** Read `os_get_android_option()` and `parseOptConfAttr()` from
`5db7111ffb9f932815baf7b299cd4db772e6d301` (fetched from the `sailfishos-mirror/mesa` mirror named
in `BASELINE.env`), and traced the precedence path end to end:
`driParseOptionInfo()` → `initOptionCache()` → `parseStaticConfig()` → `parseOptConfAttr()`.

---

### R1-2 [BLOCKING] repo root — stray files present and `tests/run_tests.py` fails

Root contains zero-byte files whose *names change between runs* — I observed `25`, `` ` ``, and
`0`` ` across three harness invocations 10 minutes apart. PROJECT_BRIEF §7 and STATUS W8 forbid any
file in the root; D8 requires a clean root.

**The recurrence test is correct** — I checked this specifically, because a test that passed while
`./25` existed would be worse than the file. It fails, with an accurate message:

```
Ran 56 tests in 1.110s
FAILED (failures=1)
AssertionError: STATUS W8: the repo root must contain only the sanctioned directories.
LIKELY ENVIRONMENT NOISE - zero-byte file(s): ['25']
```

**Failure scenario.** `docs/INSTALL.md` §2.1 presents `.\scripts\thorip.ps1 -Tests` as the
validation entry point. `thorip.ps1` line 68 fails the whole invocation on a non-zero exit code, so
every user's first command against this repo prints `error: test harness failed with exit code 1`.
A newcomer cannot distinguish "the repo is broken" from "your workstation has a bad hook".

**Attribution, stated fairly.** I do not believe this is a coder defect, and I verified why: the
files regenerate on their own. I observed `25` recreated at 12:04:51, 12:05, and 12:12:33, and
`` ` `` appear at 12:13:17 — three of those timestamps coincide with writes to `docs/PLAN.md` and
`docs/STATUS.md`, files the coder does not own. STATUS E5-01 already escalates this to the human as
a global hook-configuration problem outside the repo.

**Required change.** Not a code change: the human must fix the hook configuration named in E5-01,
then the files must be deleted and the suite must be observed green (56/56) once. I cannot sign off
D6 or D8 against a red suite regardless of cause, and I will not weaken the test to make it pass —
if any agent proposes filtering zero-byte files out of the assertion, reject that: it converts a
loud environment fault into a silent one and would let a genuine root violation through.

---

### R1-3 [MAJOR] `tests/check_driconf.py:19,50`; `config/thorip-eden.conf:55,66`; `docs/TUNING.md` §2.6 — `executable=` is hard-rejected on an unverified inference that is labelled VERIFIED

Three artifacts assert as verified fact that `executable=` / `executable_regexp=` "CANNOT match
under Turnip on Android", and `check_driconf.py` *enforces* that by failing any conf that uses
them. `config/thorip-eden.conf:55` puts the claim under the heading `Which match key works:
VERIFIED`.

Half the claim is verified and half is not. Verified (I read it): `tu_init_dri_options()` populates
only `driverName`/`applicationName`/`applicationVersion`/`engineName`/`engineVersion`, and
`driConfigFileParseParams` has no `execname` member. **Not** verified: the conclusion. Executable
matching is not disabled by that — `driParseConfigFiles()` sets it independently:

```c
   if (!execname)
      execname = os_get_option("MESA_DRICONF_EXECUTABLE_OVERRIDE");
   if (!execname)
      execname = util_get_process_name();
   ...
   userData.execName = execname;
```

and on Android `util_get_process_name()` → `__getProgramName()` → `getprogname()`
(`src/util/u_process.c`, the `DETECT_OS_ANDROID` arm). Whether bionic's `getprogname()` yields the
app's package/process name in a zygote-forked app is a question the repo never answers and cites no
source for — and Android's `Process.setArgV0()` exists precisely to rename app processes, which
makes the opposite outcome at least as likely as the one asserted.

**Failure scenario, and why this is the sharpest of the four MAJORs.** Arm 0101 exists to answer
"which match key reaches Turnip inside Eden". It probes `application_name_match` and
`engine_name_match` — both of which depend on Eden's `VkApplicationInfo` strings, which the repo
admits it could not read and describes as "a GUESS". It does **not** probe `executable=`, because
the repo's own checker forbids it. So the one candidate key whose value is *knowable without
guessing* (`dev.eden.eden_emulator`, obtainable with `adb shell pm list packages`) is the one the
probe structurally cannot test. If the inference is wrong, the project has excluded the answer to
its own flagship question (STATUS E2-02) on the basis of an unverified assumption, and no amount of
device time will surface that.

**Required change.** Either (a) demote the claim: change the `VERIFIED` heading to `UNVERIFIED
INFERENCE`, quote the `getprogname()` chain, and downgrade `check_driconf.py`'s hard rejection to a
warning; or (b) keep the prohibition but add a fifth probe block to 0101 using `executable=` with
its own marker, and record the outcome in the §4.2 decision table. (b) is better — it costs four
lines and converts an assumption into data. While you are there, document
`MESA_DRICONF_EXECUTABLE_OVERRIDE` (→ `mesa.driconf.executable.override`, 31 chars, unprefixed
only) as the third way to test this.

**How I confirmed it.** Read `driParseConfigFiles()` in `xmlconfig.c` and `__getProgramName()` in
`u_process.c` at the pinned SHA.

---

### R1-4 [MAJOR] `scripts/lib/common.sh:113` + `scripts/build.sh:247` — the `missing patches/series` guard cannot abort the build (`set -e` masked by command substitution)

`read_series()` guards with `[ -f "$f" ] || die "missing $PATCHES_DIR/series"`, but `build.sh:247`
calls it inside a command substitution feeding a heredoc:

```bash
    done <<EOF
$(read_series)
EOF
```

`die`'s `exit 1` terminates only the substitution subshell. `set -e` does not propagate from a
command substitution used in a heredoc body, so the guard prints an error to stderr and the build
continues with an empty patch list.

**Failure scenario.** Today `patches/series` is intentionally empty, so a zero-patch build is the
expected output and the impact is cosmetic. But the file's own header promises "the first arm to
survive the PLAN §6 protocol … gets promoted into this file". Once it is non-empty, a rename, a
`.gitignore` accident, or a bad checkout makes `scripts/build.sh` print
`error: missing …/patches/series`, keep going, compile upstream Turnip, label the output
`out/default/`, and package it as
`thorip-26.2.0-rc3-default-<date>-<sha>.adpkg.zip` with `packageVersion` claiming the default arm.
A device owner then A/Bs that package against `--baseline` and measures nothing, forever, with no
way to tell why. This is precisely the "silence is worse than failure" case `INSTALL.md` §2.3
claims the pipeline is hardened against.

`read_arms()` is masked the same way via `arm_group()` (`common.sh:130`) and `resolve_patch()`
(`common.sh:142,147`).

**Required change.** Do not call `read_series`/`read_arms` inside `$( )` for control flow. Either
capture with a plain assignment first (`series_text="$(read_series)"` — a simple assignment *does*
honour `set -e`) and then feed `<<<"$series_text"`, or assert existence in `build.sh` before the
loop: `[ -f "$PATCHES_DIR/series" ] || die …`. Add a test that renames `patches/series` and asserts
`build.sh` exits non-zero.

**How I confirmed it.** Reduced the exact construct to a standalone script and ran it under
`set -euo pipefail`: the guard printed `error: missing /nonexistent/series` and the script exited
**0** with an empty list.

---

### R1-5 [MAJOR] `config/thorip-eden.conf` — the D4 reference profile does not match the patches it claims to mirror

The file's header says it exists "because it is useful to see every candidate arm side by side in
one deletable place", and it is the artifact satisfying PROJECT_BRIEF §5's "config/ contains …
Eden/TOTK app profile". It does not faithfully show the arms:

- Patches 0102–0105 each add **two** blocks: an `<application application_name_match="[Ee]den|[Yy]uzu">`
  *and* an `<engine engine_name_match="[Ee]den|[Yy]uzu">`, both setting the same option.
- The reference profile carries only the `<application>` block for each of those four arms. Its
  only `<engine>` elements belong to the 0101 probe.

Measured: the profile parses as **7 `<application>`, 2 `<engine>`**; the patched upstream conf for
each of 0102–0105 parses as **10 `<application>`, 8 `<engine>`** against an unpatched baseline of
9/7 — i.e. +1 application and +1 engine per arm.

**Failure scenario.** The `<engine>` half is not decoration: it is the *only* half that fires if
Eden sets `pEngineName` but not a matching `pApplicationName`. A reviewer or device owner who reads
`config/thorip-eden.conf` to understand what a build does concludes the arms are
application-name-matched only, designs the probe interpretation around that, and misreads a
`thorip-probe-ENGINE-eden` result as "the profile will not apply" when in fact it will. Nothing in
`tests/` compares the two, so this drift is unguarded and will recur.

**Required change.** Mirror the patches exactly (add the four `<engine>` blocks), and add a test
that extracts the added `<application>`/`<engine>`/`<option>` set from each patch in
`patches/series.arms` and asserts `config/thorip-eden.conf` contains exactly their union — so the
reference file cannot drift from the patches again.

**How I confirmed it.** Enumerated elements in both files with `tests/check_driconf.py` and by
grepping `^+.*<engine` / `^+.*<application` in each patch; applied each patch to a reconstructed
repo holding the real upstream blob and re-counted.

---

### R1-6 [MAJOR] `patches/0104-eden-driconf-allow-concurrent-binning.patch:34,77` — the patch's own HOW TO MEASURE requires a build the tooling refuses and no patch provides

Line 34 (RISK): "this must be A/B'd together with the LRZ arm 0105 rather than only in isolation."
Line 77 (HOW TO MEASURE): "Then repeat the winning arm combined with 0105 to check the LRZ
interaction."

There is no way to do that. `scripts/build.sh:71` now refuses a second `--with=` unconditionally
(correctly — see R1-22), and no combined patch exists. `docs/TUNING.md` §7 was updated mid-review to
say a combined build "needs a purpose-made patch that sets both options", but the patch header —
which is the artifact D3 audits ("every patch states … how to measure") — still states an
unexecutable step and offers no alternative.

**Failure scenario.** The one arm whose risk section explicitly says isolation is insufficient
cannot be measured as its own header requires. A device owner reads line 77, runs
`scripts/build.sh --with=0104 --with=0105`, is refused, and either gives up on the interaction test
or — worse — reports 0104 as "measured" on the strength of the isolated run the patch itself
declares inadequate.

**Required change.** Either add `0106-eden-driconf-cb-plus-lrz.patch` (one patch setting both
options, same anchor, same header discipline, listed in `series.arms`), or rewrite 0104's lines 34
and 77 to state plainly that the combination test is deferred and requires a new patch, and record
it as an open task. Do not leave a measurement instruction that the build system rejects.

**How I confirmed it.** Ran the four cross-group pair combinations against a reconstructed
upstream repo; every pair failed on the second `git am --3way`. Confirmed `build.sh` refuses two
`--with=` flags before the toolchain checks.

---

### R1-23 [MAJOR] `tests/run_tests.py:107-108` — the D8 gate was widened to bless two directories PROJECT_BRIEF §7 forbids, without the E5 escalation W8 requires

```python
    ALLOWED_DIRS = {"docs", "patches", "scripts", "config", "src", "tests",
                    ".claude", ".git", "out", ".work"}
```

PROJECT_BRIEF §7 lists six directories; STATUS W8 permits those plus `.claude` and git metadata,
and its correction path is explicit: "If an agent believes a root file is genuinely required (e.g.
`LICENSE`), it escalates (E5) — it does not just create it." `out` and `.work` were added to the
allowlist instead. `out/` is in the repo root right now.

**Why this is MAJOR and not polish.** This test *is* the D8 audit gate. A gate that is weaker than
the rule it enforces is worse than no gate, because the PM's DoD table reads green off it. The
concrete consequence: build outputs and a several-hundred-megabyte NDK/Mesa cache (`.work/`) land
inside the repo tree with the harness's blessing, and the next agent that wants a convenient root
directory has a precedent for editing the allowlist rather than escalating. The coder identified
this itself and correctly called it "the actual violation" — I agree, and I am logging it at the
severity the governance rule implies rather than the severity the blast radius implies.

**Disclosure:** `out/` exists in part because *I* ran `bash scripts/ab-test.sh --arm=0104
--no-build` during this review, which created `out/ab-0104/`. `.work/` does not currently exist. The
finding is about the allowlist, not about who created the directory.

**Required change.** Either escalate E5 to have `out/` and `.work/` sanctioned as build-output
exceptions to brief §7 and record the ruling in STATUS, or move both outside the repo (default
`OUT_ROOT` and `THORIP_WORK` to a sibling directory or a temp path) and remove them from
`ALLOWED_DIRS`. Do not leave the allowlist as the de facto amendment to the brief. Separately, the
docstring on `test_root_contains_no_stray_files` claims "the repo root must contain only the
sanctioned directories" while that test asserts on files only — the directory half is a different
test. Narrow the docstring to what the test checks.

---

### R1-7 [MINOR] `docs/INSTALL.md:133` — stale "per group" arm-exclusion claim

"Only one arm per group can be applied per build." The enforced rule is stricter: one arm per
build, full stop (`build.sh:71`, `patches/series.arms:12`, `docs/TUNING.md` §8). A reader believes
`--with=0104 --with=0105` is legal. **Fix:** change to "Only one arm can be applied per build,
regardless of group" and add a test asserting `INSTALL.md` does not contain "per group".

### R1-8 [MINOR] `patches/0101:65`, `patches/0102:53`, `docs/TUNING.md:249` — the load-bearing W6 precedence claim cites the wrong function

All three say the env/property override works because `driParseOptionInfo()` "applies
`os_get_option(<raw option name>)` over the parsed value". It does not: `driParseOptionInfo()`
applies the override over the **built-in default**, and it runs *before* the conf file is parsed.
The thing that actually makes env/property beat a matching driconf section is
`parseOptConfAttr()`'s `else if (os_get_option(cache->info[opt].name))` branch, which discards the
conf value and logs `ATTENTION: option value of option %s ignored.` — a *different* message from
the one quoted at `TUNING.md:251`. The conclusion (env/property wins) is correct; the citation is
not, and this is the single claim every arm's kill-switch rests on. A reviewer who checks the cited
function finds the override applied to the default and may reasonably conclude the profile wins.
**Fix:** cite `parseOptConfAttr()` and quote the `option value … ignored` message as the on-device
confirmation string.

### R1-9 [MINOR] `scripts/build.sh:10,41` — `--exclude=` is inert and its documented example is impossible

`--help` advertises `scripts/build.sh --exclude=0001`. There is no patch 0001 and there cannot be:
`tests/test_series.py::test_numbering_is_gapless` blocks numbering at hundreds boundaries, so the
first valid number is 0101. `--exclude=` also only affects the `default` branch, so it is silently
ignored with `--only=` or `--baseline`, and it can never do anything at all while `patches/series`
is empty. **Fix:** change the example to `--exclude=0101`, reject `--exclude=` in `only`/`baseline`
modes with a message, and warn when an `--exclude=` value matched nothing.

### R1-10 [MINOR] `scripts/build.sh:45,375` — `--out=` accepts an empty value and then `rm -rf` on a root-relative path

`--out=` sets `OUT_ROOT` with no validation; `OUT_DIR="$OUT_ROOT/$BUILD_LABEL"` is then
`rm -rf`'d. `--out=` (empty) yields `rm -rf "/default"`, executed as root in the container. Bounded
(never `rm -rf /`, since `BUILD_LABEL` is always non-empty) but it is unvalidated input reaching
`rm -rf`. **Fix:** `[ -n "$OUT_ROOT" ] || die`, and reject a value that is `/` or does not look
like a path under the repo or an absolute directory the caller owns.

### R1-11 [MINOR] `tests/run_tests.py:203,169` — the W2/D7 hygiene gate can pass vacuously and does not implement W2's own indicative-mood clause

`test_no_performance_claims` and `test_hypothesis_blocks_are_labelled` both `continue` on
`if not os.path.isfile(path)`. Rename or delete `docs/TUNING.md` and the D7 gate goes green with
nothing checked. Separately, `CLAIM_PATTERNS` only match *number + unit + verb* forms, whereas
STATUS W2 explicitly also forbids "comparative language ('smoother', 'reduces stutter') stated in
past tense or indicative mood". No pattern catches an unqualified "this reduces stutter". (I grepped
the repo for that class by hand and found none — the gate is currently under-implemented, not
currently violated.) **Fix:** assert each `OWNED` path exists rather than skipping it, and add
indicative-mood patterns for at least `smoother|reduces stutter|less stutter|is faster|improves`
outside a HYPOTHESIS block.

### R1-12 [MINOR] `patches/0103:10` — `has_hw_bin_scaling` attributed to the wrong device-info struct

The patch cites "`has_hw_bin_scaling = True` (a7xx_base, `src/freedreno/common/freedreno_devices.py`)".
At the pinned SHA the flag is set in **`a7xx_gen2`** (line 856), not `a7xx_base` (773–834). The
conclusion still holds for a740, whose `A6xxGPUInfo` is `[a7xx_base, a7xx_gen2]`, so this is a
citation error and not a W1 correctness error — but W1 exists so a reader can re-derive the value
from the named symbol, and here they cannot. **Fix:** cite `a7xx_gen2`, and note that a740 inherits
it via `[a7xx_base, a7xx_gen2]`. (For contrast, 0104's `has_lrz_feedback` / `has_lrz_dir_tracking`
→ `a7xx_base` citation is exactly right; lines 807–808.)

### R1-13 [MINOR] `scripts/validate-package.sh:151` — the `--zip=` path never checks the exact member set

The "exactly two members" assertion lives only in `scripts/package.sh:93` (`set(names) != expected`).
`validate-package.sh --zip=` — the entry point the header presents for validating a *finished*
package — rejects non-root-level members but accepts extra root-level ones. A downloaded or
tampered `.adpkg.zip` containing a third file passes the validator the docs point users at. The
staged-dir branch only `warn`s. **Fix:** move the exact-member-set assertion into
`validate-package.sh` so both entry points enforce it, and make the staged-dir stray check a
failure for anything that would be zipped.

### R1-14 [MINOR] `tests/` — no coverage for `package.sh`, `validate-package.sh` or `ab-test.sh`; the reference-profile check omits `--declared`

`elfcheck.py`, `gen_meta.py` and `check_driconf.py` have real self-tests. The three shell scripts a
device owner actually runs have none — and all three are testable offline: I exercised
`validate-package.sh` through seven paths (good dir, `libraryName` mismatch, `minApi` mismatch,
stray file, nested zip member, missing zip, mutually-exclusive flags) and `ab-test.sh --arm=0104
--no-build` by hand, and all behaved correctly. That correctness is currently unpinned. Separately,
`test_artifacts.DriconfChecker.test_reference_profile_is_valid` calls `check_driconf.py` **without**
`--declared`, so no test ever validates that `config/thorip-eden.conf`'s option names are real —
the very check that catches an invented driconf key. (I ran it with `--declared` against the real
`tu_drirc_gen.py`: it passes today.) **Fix:** add offline tests for the three scripts using the
existing synthetic-ELF fixture, and vendor the declared option-name list (or a test that fetches it
when network is available) so the reference profile's names are checked.

### R1-15 [MINOR] `config/android-aarch64-cross.meson.in:16-17` — the cross file depends on the per-API NDK clang wrapper script

`c = '@NDK_BIN@/@CLANG_TRIPLE@-clang'` resolves to `aarch64-linux-android33-clang`, a per-API-level
wrapper script. I could not verify from this host that NDK r29 still ships those wrappers (it would
mean downloading 747 MiB), and the NDK has been moving away from them in favour of
`clang --target=<triple><api>`. `build.sh` fails loudly and actionably if the file is absent
(`[ -x "$CC_BIN" ] || die …`), so this is a documented risk rather than a silent one — but it is a
risk taken for no benefit. **Fix:** use `clang` / `clang++` with
`c_args += ['--target=@CLANG_TRIPLE@']` (and the same for link args), which is wrapper-independent,
or record explicitly in `BASELINE.env` that the wrapper's presence in r29 is unverified.

### R1-16 [MINOR] `scripts/build.sh:204` — every invocation forces a full Mesa rebuild, so `ab-test.sh` compiles Mesa twice from scratch

`git -C "$SRC" clean -qxdf` runs unconditionally after checkout, and `rm -rf "$BUILD_DIR"` follows
at line 302. Correct for reproducibility; expensive in practice.
`scripts/ab-test.sh --arm=NNNN` then runs `build.sh --baseline` followed by `build.sh --with=NNNN`,
i.e. two cold Mesa builds, for a five-line XML difference. **Fix:** keep the clean for `--baseline`
and for a changed pin, but allow an opt-in `--incremental` that skips `clean`/`rm -rf` and records
"NOT A CLEAN BUILD" in `MANIFEST.txt` so no measurement can silently cite a dirty tree.

### R1-24 [MINOR] `tests/test_series.py:226-249` — the W3 path gate validates prefixes, so a plausible-but-nonexistent upstream path passes

`test_touches_only_real_upstream_paths` checks that each `+++ b/` path starts with
`src/freedreno/`, `src/util/`, `src/vulkan/`, `meson.build` or `meson.options`, and blacklists five
known-invented names. It cannot confirm a path *exists*, because the harness has no Mesa tree. A
patch touching `src/freedreno/vulkan/tu_tiling_heuristic.cc` — plausible, correctly prefixed, not on
the blacklist — passes.

STATUS W3 calls invented Mesa paths the "highest-probability failure mode" of this project and makes
them BLOCKING. The gate meant to catch them is a prefix check with a five-entry denylist. It is
adequate today only because all five patches touch exactly one file whose existence I verified by
hand at the pinned SHA; it stops being adequate the moment a sixth patch touches a second file.

**Required change.** Make the check positive rather than negative: vendor a manifest of the file
paths present under `src/freedreno/`, `src/util/` and `src/vulkan/` at the pinned SHA (generated
once, committed, regenerated on re-pin — it is a text file, not a tree), and assert every `+++ b/`
path is a member. Cheaper alternative if that is too heavy: assert every touched path also appears
in a per-patch `VERIFIED-AGAINST-UPSTREAM` block alongside the `git show <sha>:<path>` command that
anchors it, and require that block to name every path the diff touches.

**How I confirmed it.** Read the test; confirmed by construction that the assertion is
`p.startswith(allowed_prefixes)` plus a substring denylist, with no existence check and no Mesa
tree available to the harness.

---

### R1-17 [NIT] `scripts/build.sh:34` — `--help` prints source code

`usage() { sed -n '2,20p' ... }` spans past the comment block, so `--help` emits
`set -euo pipefail`, `shellcheck source=lib/common.sh`, and the `. "$(cd "$(dirname …` line.
Confirmed by running it. **Fix:** end the range at 15, or delimit the block with a sentinel.

### R1-18 [NIT] `tests/check_driconf.py:35,40` — `blake3` is not in `driconf.dtd` at the pinned SHA

The comment reads "From `src/util/driconf.dtd` at the pinned SHA", but the DTD's `<!ATTLIST
application>` lists `name executable executable_regexp sha1 application_name_match
application_versions` — no `blake3`. The checker is laxer than it claims. **Fix:** drop `blake3` or
change the comment to say it is a forward-compatibility allowance.

### R1-19 [NIT] `tests/test_series.py:151-153` — a source-text test is gated on `bash` it never invokes

`test_refusal_precedes_toolchain_checks` only reads `build.sh` as text, but carries
`@skipIf(shutil.which("bash") is None)`. On a bash-less host the guard-ordering assertion silently
disappears along with the two tests that genuinely need bash. **Fix:** remove the decorator from
that one test.

### R1-20 [NIT] all profile arms — the match regexes are unanchored substrings

`[Ee]den` matches inside unrelated names ("Sweden" is the obvious one); `application_name_match`
compiles with `REG_EXTENDED` and matches as a substring, which `config/thorip-eden.conf:69-71`
correctly documents. Harmless under AdrenoTools, where only Eden loads the library, and the file
states the widening is deliberate. Worth one sentence acknowledging the false-positive class in
case the profile is ever proposed upstream.

### R1-21 [NIT] `scripts/ab-test.sh:30,40` — the tester's results file is written into the build-output tree

`RESULTS="$REPO_ROOT/out/ab-$ARM"`. `out/` is where `build.sh` does `rm -rf` per label and where
`--out=` can redirect away from; it is the least durable place in the repo for the one artifact that
will eventually contain real measured data. **Fix:** write the template to `docs/results/` (or print
it to stdout and tell the tester where to paste it), and say in the template that it must be moved
out of `out/` before it is filled in.

---

### R1-22 [RESOLVED — was BLOCKING] `scripts/build.sh` / `patches/series.arms` — per-group arm exclusion permitted combinations that cannot apply

Logged by number per the PM's process ruling in STATUS §7, and **verified independently by me, not
accepted on the coder's report.**

The defect: the previous guard refused two arms only within a `series.arms` group, while all five
arms insert at the same anchor (immediately before `</device>`), so *any* two conflict. The guard's
own die message asserted "at most one can apply" while permitting cross-group pairs.

My verification, on a git repository reconstructed to contain the genuine upstream blob
(`git hash-object` of the fetched file = `0596f6c0e568399b0604f4dd7f5482181735f16a`, matching
`MESA_ANCHOR_BLOB`): I applied four cross- and same-group pairs with `git am --3way` — `0104+0105`,
`0101+0102`, `0101+0104`, `0102+0104+0105`. Every one failed on the second patch. I did not run all
20 pairs; the mechanism (identical insertion point, add/add merge) accounts for the rest and the
coder's 20-of-20 matrix is consistent with what I observed.

Current state at the 12:14 snapshot: `build.sh:71` refuses `>1 --with=` unconditionally, before
`load_baseline` and the toolchain checks, with a message naming both correct alternatives;
`series.arms:8-26` demotes `<group>` to metadata; `TUNING.md` §8 records the constraint; four tests
in `test_series.ArmExclusion` pin it. **RESOLVED.** The residual documentation drift is R1-7, and
the residual unexecutable procedure is R1-6.

I agree with the coder's own caveat that the ordering assertion
(`test_refusal_precedes_toolchain_checks`) is the weaker half: it is a source-text test, and it is
also mis-gated (R1-19). The load-bearing evidence is that `bash scripts/build.sh --with=0104
--with=0105` exits 1 on this NDK-less host, which I reproduced.

---

### R1-25 [CONFIRMED] `patches/0102`–`0105` — the double `<application>` + `<engine>` block is a no-op on double match

The coder's claim is **correct**, and its cited line numbers are exact. Verified at the pinned SHA:

- `xmlconfig.c:811-812` — `regcomp(application_name_match, REG_EXTENDED|REG_NOSUB)` then
  `regexec(&re, data->applicationName, ...)`; `:848-849` the engine equivalent on
  `data->engineName`. Unanchored substring matching, as `config/thorip-eden.conf:69-71` documents.
- `parseStaticConfig()` (`:1248`) iterates `driconf[]` in array order, so file order is apply order.
- `parseOptConfAttr()` (`:930`) writes into `cache->values[opt]`, so a later match overwrites.

Both blocks in each of 0102–0105 set the *same* option to the *same* value, so a double match
re-sets the option to what it already held. Harmless. Arm 0101 is correctly identified as the
deliberate exception where last-match-wins carries the information.

**The NULL-deref question is also correctly answered.** `regexec` is called with no NULL check, but
`driParseConfigFiles()` normalises at `:1352` and `:1354`:

```c
   userData.applicationName = params->applicationName ? params->applicationName : "";
   userData.engineName = params->engineName ? params->engineName : "";
```

so an app passing no `VkApplicationInfo` yields `""`, not `NULL`. Unreachable, and upstream's own
`application_name_match` sections rely on the same normalisation. Good catch to check it; good
conclusion.

**One thing the coder did not check, which I did, because it would have been fatal.**
`xmlconfig.c:47-56` defines a stub under `#ifdef NO_REGEX`:

```c
static inline int regexec(regex_t *r, const char *s, int n, void *p, int f) { return REG_NOMATCH; }
```

If `NO_REGEX` were defined for this build, **every** `application_name_match` and
`engine_name_match` in the repo would silently never match — all five arms inert, including 0101's
`.*` CONTROL, and E2-02 would be answered "no" by construction rather than by Eden's strings. It is
**not** defined here: the top-level `meson.build:1859-1866` gates that branch on
`host_machine.system() == 'windows'`, and the cross file sets `system = 'android'`, so
`dep_regex = null_dep` and bionic's real `<regex.h>` is used. No finding — but this belongs in
`config/thorip-eden.conf`'s "which match key works" section as one more precondition that was
checked rather than assumed, because a future `-DNO_REGEX` or a cross-file change would silently
void the entire profile deliverable with no build failure and no log line.

### R1-26 [RESOLVED] `patches/0101` — the probe was circular; the `.*` CONTROL block fixes it

Verified. The current 0101 (regenerated 12:09:27) contains
`<application name="thorip probe CONTROL matches everything" application_name_match=".*">` placed
first among thorip's blocks, and it does what is claimed: names normalise to `""`, matching is
unanchored `regexec`, so `.*` fires unconditionally — including for an app that passes no
`VkApplicationInfo`. Placement first is right, since later blocks must be able to override it.
`docs/TUNING.md` §4.2 now separates "driconf works but our regexes are wrong"
(`thorip-probe-CONTROL-only`) from "static driconf never applied" (name unchanged). That was the
missing discriminator and it materially improves the one arm the whole backlog depends on. The
patch still applies cleanly and still passes `check_driconf.py` against the real `tu_drirc_gen.py`
(12 application / 9 engine / 25 option elements) — I re-ran both against the regenerated patch.

The "a driver-global option was not available" justification is also correct:
`driconf.dtd` at the pinned SHA declares `<!ELEMENT device (application | engine)*>`, so an
`<option>` cannot be a child of `<device>`.

The NEVER-SHIP header is present (`patches/0101:116`), and I verified the containment claim:
`force_vk_devicename` appears 9 times in 0101 and **0 times** in 0102–0105. Compliance with the
planner's new rule is real, not asserted.

Two notes, neither a new finding. First, R1-1 is a defect *inside* this arm's kill-switch and is
unaffected by the CONTROL fix. Second, the coder is holding the "not valid for performance
measurement" wording out of the patch header per the PM — that is the right call procedurally, but
the header currently warns only about shipping, not about measuring, so `patches/0101` is the one
artifact that does not yet say a 0101 frametime log is inadmissible. Add it when the PM releases the
hold; it is the header a device owner reads.

### R1-27 [RESOLVED] `docs/TUNING.md` §1, §5 — B2 reframed from "no patch needed" to "not a deliverable"

Verified and endorsed. `TUNING.md:21` now reads
`| B2 | Android on-disk shader cache | **not a deliverable** — power-user docs, §5 | off (upstream) | unmeasured |`
and `:260` retitles §5 "on-disk shader cache: power-user documentation, NOT a thorip deliverable".
The measured-status cell is still `unmeasured`, so `test_tuning_marks_everything_unmeasured` still
covers the row.

This is the right correction and it moved in the honest direction. "No patch needed" read as a win
(*upstream already does this*) when the truth is a limitation (*we cannot deliver this to a non-root
user*). Both `setprop` names in §5 do fit `PROP_NAME_MAX` — `debug.mesa.shader.cache.disable` is
exactly 31 and `debug.mesa.shader.cache.dir` is 27 — so the instructions themselves are sound for
anyone who can run `setprop`; the honest part is conceding how few users that is.

---

## What is actually good

Short, and each item is something I tried to break and could not.

1. **The pin is real and every checkable pin claim is exactly right.** `mesa-26.2.0-rc3` is an
   annotated tag peeling to `5db7111ffb9f932815baf7b299cd4db772e6d301` ("VERSION: bump for
   26.2.0-rc3", Eric Engestrom, 2026-07-29). `MESA_ANCHOR_BLOB` matches `git hash-object` of the
   fetched file byte-for-byte. `NDK_ZIP_BYTES=783549481` matches the live `Content-Length` exactly.
   `DOCKER_BASE_DIGEST` matches the current `debian:trixie-slim` manifest digest from the registry
   API. Four independent pins, four exact matches. `NDK_SHA256` is left empty *and labelled* rather
   than invented — that is the right call.

2. **The rc3-over-26.1.x justification is correct.** I listed
   `src/freedreno/vulkan` at `mesa-26.1.6`: 76 entries, **zero** matching `drirc`, `defaults` or
   `.conf`. Both `00-turnip-defaults.conf` and `tu_drirc_gen.py` genuinely do not exist there.
   Pinning a release candidate is therefore a reasoned trade, recorded with its caveat, not
   carelessness.

3. **The patches are real diffs that really apply.** All five apply cleanly with `git am --3way`,
   and the patched XML passes `check_driconf.py` against the real `tu_drirc_gen.py` in every case.
   The hunk header `@@ -117,5` is correct: the upstream file is 121 lines and lines 117–121 are
   exactly the quoted context.

4. **Every driconf option name is genuinely declared** at the pinned SHA — `tu_autotune_algorithm`
   (`perf_options`), `tu_allow_concurrent_binning` (`perf_options`, default `False`),
   `disable_conservative_lrz` (`misc_options`), and `force_vk_devicename` (in
   `VALID_COMMON_VK_OPTIONS`, injected by `add_common_vk_options`). `drirc_validate()` will accept
   all four. The quoted upstream comments (the "regresses performance on desktop games" rationale
   and the conservative-LRZ paragraph) are verbatim.

5. **The W6 verification is unusually careful and mostly right.** `tu_device.cc:1311` is the exact
   line using `drirc.debug.force_vk_devicename` gated on `strlen() > 0`. The
   `TU_DEBUG(NO_CONCURRENT_BINNING)`/`FORCE_CONCURRENT_BINNING` block really does run *after*
   `turnip_parse_dri_options()`. And I recomputed all **nine** rows of the `PROP_NAME_MAX` table
   independently — every one is arithmetically correct, including the non-obvious cases
   (`debug.mesa.shader.cache.disable` at exactly 31, `mesa.tu.allow.concurrent.binning` at 32 and
   therefore unreachable in *every* form). The coder's self-reported weakness "derived arithmetic,
   not observed" is honest and the arithmetic survives audit. R1-1 is a semantic gap in that
   framing, not an error in it.

6. **The B2 correction overturns the PLAN, correctly.** `disk_cache_os.c` really does have
   `#if defined(SHADER_CACHE_DISABLE_BY_DEFAULT) || DETECT_OS_ANDROID` → `disable_by_default = true`,
   and the upstream comment really does spell out `mesa.shader.cache.disable=false` plus
   `mesa.shader.cache.dir`. Concluding "no source patch needed" and declining to write
   uncompilable C is the right engineering call, and `build.sh:296-303` records the reasoning where
   the next person will find it.

7. **Every meson flag exists with a legal value.** I checked fifteen against upstream
   `meson.options`: `platforms` does list `android`; `platform-sdk-version` has `min: 25` so 33 is
   valid; `freedreno-kmds` does list `kgsl`; `egl`/`gles1`/`gles2`/`llvm`/`android-libbacktrace` are
   feature options accepting `disabled`; `glx` is a combo accepting `disabled`. The build target is
   `shared_library('vulkan_freedreno', …)` in `src/freedreno/vulkan/meson.build`, so `build.sh`'s
   hard-coded `SO_SRC` path is right. The self-reported weakness "the flag combination is
   unexercised" is if anything *overstated*: nothing in it is wrong, only unrun.

8. **No fabricated performance claims — I looked hard.** Grepped coder-owned files for
   number+unit+claim forms and for indicative-mood comparatives. Every numeric hit is a protocol
   threshold ("frames over 25 ms", "battery ≥ 80%") or a hardware fact ("120 Hz panel", "30 fps
   title", "8.3/16.6 ms"). D7 is clean on substance. The sustained-vs-peak discipline is real too:
   every arm has a SUSTAINED-COST ANALYSIS, and 0102 volunteers that it is thermally negative and
   "expected to be the losing arm" — that is the opposite of salesmanship.

9. **The artifact validators are genuine gates, not decoration.** The synthetic-ELF fixtures are
   real ELF64 objects and `elfcheck.py` correctly rejects x86-64, a renamed soname, a missing
   soname, a missing ICD export, 32-bit and non-ELF. `validate-package.sh` behaved correctly on all
   seven paths I threw at it, including the zip path-traversal guard. And the W8 recurrence test
   **fails** while `./25` exists, which is the single most important thing about it.

10. **The profile-delivery preconditions hold all the way down, including one nobody checked.**
    Beyond the coder's verified chain, I confirmed that `xmlconfig.c`'s `#ifdef NO_REGEX` stub —
    which makes `regexec()` return `REG_NOMATCH` unconditionally and would silently void every arm
    including 0101's `.*` control — is gated on `host_machine.system() == 'windows'` and is
    therefore inactive for this build. That is four independent links (`use_xmlconfig` off →
    `driconf_static.h` → `parseStaticConfig()` → real `regexec` on normalised names) and all four
    hold.

11. **The self-reporting is the best process artifact here.** The coder volunteered a BLOCKING-class
    defect in its own guard (R1-22) with a 20-of-20 test matrix rather than an argument, volunteered
    two weaknesses in gates it had written (R1-23, R1-24) that I had not found and that are both
    real, corrected a claim in its own favour to one against it (R1-27), and separated "proven" from
    "not proven" without being asked. It also declined to smuggle in a wording change the PM had put
    on hold. Every factual claim in that report that I could check independently was correct,
    including exact line numbers in a file it read from a mirror. That is the behaviour that makes an
    adversarial review cheap, and it is why this rejection is a short list of specific defects rather
    than a demand to start over.

---

## The question the project must answer

**Is there a named human with an AYN Thor Pro who has agreed to run `docs/TUNING.md` §3 — and if
not, why is the next unit of work another patch instead of finding them?**

Everything else follows from that. This repo is, on the evidence, a genuinely good measurement
harness and packaging pipeline wrapped around an experiment that nobody can run. Built with
defaults it emits output bit-identical to upstream Mesa; the word "fork" is doing work the artifact
does not. That is defensible — the PM has escalated it as E2-01 for ratification, and unbuildable C
would be worse — but it means the project's entire value is contingent on a single event that has
not been scheduled and that no agent here can cause.

And the contingency is compounded, not merely deferred. Four of the five arms change a value whose
*delivery* mechanism — driconf application/engine-name matching inside a zygote-forked Android app
loaded via AdrenoTools — has never been observed to work for Turnip by anyone, including this
project, which describes its own regexes as "a GUESS". Arm 0101 exists to collapse that
uncertainty, and the coder strengthened it mid-review with a `.*` CONTROL block, which was the right
instinct and materially improves it. But per R1-3 the probe still cannot test the one match key
whose value is knowable without guessing. So today every arm sits in a superposition where "no
effect" and "never matched" are indistinguishable, and the project has excluded one of the three
ways out of that superposition on the strength of an unverified inference it labelled VERIFIED.

The honest framing: PROJECT_BRIEF §5's Definition of Done is met *textually* — there is a
one-command build, discrete documented revertable patches, a config profile, install and A/B and
rollback docs — and it is not met *substantively*, because §5 never anticipated a fork whose
default build changes nothing and whose five candidate changes have zero evidence of reaching the
device. Do not paper over that gap by promoting an arm into `patches/series` to make the fork "do
something"; W6 forbids it and it would be the single worst decision available. Either recruit a
tester and run 0101 first, or re-scope the deliverable in writing as what it honestly is: an
a740/Eden **A/B testing kit** for Turnip, with five hypotheses attached and none proven.
