# Attribution

This repository contains and derives from work that is **not its own**. This file records what
came from where, so nobody is credited for code they did not write.

## Mesa / Turnip

thorip is a patch series against **Mesa**, the upstream 3D graphics library, and specifically its
Turnip Vulkan driver for Qualcomm Adreno GPUs (`src/freedreno/vulkan/`).

- Upstream: <https://gitlab.freedesktop.org/mesa/mesa>
- Licence: MIT (see `LICENSE`)
- Pinned baseline: `mesa-26.2.0-rc3` @ `5db7111ffb9f932815baf7b299cd4db772e6d301`

Mesa is the work of hundreds of contributors. thorip claims no authorship of any Mesa code. The
patches in `patches/` are small deltas against it; the overwhelming majority of any driver built
from this repository is upstream Mesa's work, not ours.

## Upstream merge request !39751 — arms 0201 and 0203

**This is the important one.**

Arms `0201-kgsl-timeline-sync-mr39751.patch` and `0203-kgsl-timeline-sync-enabled.patch` embed and
redistribute upstream Mesa merge request **!39751** (KGSL timeline synchronization), roughly 46 KB
of C.

**That code is not thorip's work.** thorip's own contribution to those two arms is a *single
boolean literal* gating which sync implementation gets selected — two added lines across 57 KB.
Everything else is upstream's.

- Merge request: <https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/39751>
- Community copy used for verification, byte-identical to the above:
  <https://github.com/whitebelyash/AdrenoToolsDrivers> (`patches/39751.diff`)
- Verified content: 46549 bytes, sha256 `fff9242769d79fda…` — pinned by hash in
  `scripts/regen-kgsl-arms.sh`, which refuses to run if upstream revises the MR.

### Unresolved: the author's name

The patch files carry `From: thorip <thorip@invalid.local>` — a **synthetic placeholder**, not a
claim of authorship, and not the name of any real person. It exists because `git format-patch`
requires an author field.

We were **unable to determine the MR author's name.** `gitlab.freedesktop.org` is behind Anubis
anti-scraping protection and returns Access Denied to automated fetches, including its REST API,
and the author is not present in any indexed mirror we could reach. We chose to leave a visible
placeholder and document the gap here rather than guess at a name and risk crediting the wrong
person.

**If you are the author of MR !39751, or you know who is:** please open an issue. We will rewrite
the patch headers to credit you properly and regenerate the arms. This is a gap to be fixed, not a
position we are defending.

Note that the MR was still under upstream review at the time of pinning, so it may have been
revised, reassigned, merged, or rejected since. `scripts/regen-kgsl-arms.sh` will refuse to
regenerate if the content hash no longer matches, which is the intended signal to re-check both the
provenance and the ungated-hunk analysis in `0201`'s header.

## Reference implementations consulted

These were read for approach and packaging conventions. No code was copied from them:

- [whitebelyash/mesa-unified](https://github.com/whitebelyash/mesa-unified) — branch `turnip/gen8`
- [whitebelyash/AdrenoToolsDrivers](https://github.com/whitebelyash/AdrenoToolsDrivers) — build script, MR copy
- [The412Banner/Banners-Turnip](https://github.com/The412Banner/Banners-Turnip) — documents that its
  A6xx/A7xx builds are pure `mesa/main` with no source patches, which is the model this project adopted
- [MrPurple666/purple-turnip](https://github.com/MrPurple666/purple-turnip) — release/packaging reference.
  Worth recording: this is **not** a source fork. It is one commit containing only a README, with all
  releases shipped as prebuilt `.adpkg.zip` assets. There is no patch series there to fork, which is why
  thorip forks upstream Mesa directly.

## AdrenoTools

The `.adpkg.zip` package format and `meta.json` schema are defined by
[libadrenotools](https://github.com/bylaws/libadrenotools) (`tools/ADPKG.md`). The driver soname
must remain `libvulkan_freedreno.so` for AdrenoTools compatibility; thorip's identity lives in
`meta.json`, never in the soname.

## Hardware documentation

Adreno 740 device characteristics (`num_ccu = 6`, `tile_align_w = 96`, `has_lrz_feedback`,
dual LRZ buffers with `LRZ_FLIP_BUFFER`, etc.) are read from Mesa's own
`src/freedreno/common/freedreno_devices.py` at the pinned SHA, not from vendor documentation.
