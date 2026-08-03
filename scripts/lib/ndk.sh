#!/usr/bin/env bash
# thorip NDK provisioning. Sourced by scripts/build.sh; not executable alone.
#
# Split out of build.sh to keep that file under the 500-line project limit
# (REVIEW.md R1-14 neighbourhood / CLAUDE.md file-size rule). The behaviour is
# unchanged: download the pinned NDK if absent, verify what we can verify, and
# refuse to proceed on a mismatch.
#
# Requires (from load_baseline): NDK_VERSION NDK_ZIP_URL NDK_ZIP_BYTES
#                               NDK_SHA256 CLANG_TRIPLE PLATFORM_SDK_VERSION
# Requires (from build.sh):      WORK_ROOT
# Exports: NDK_ROOT NDK_BIN NDK_REVISION NDK_ACTUAL_SHA256 CC_BIN CLANG_VERSION

# provision_ndk — ensure a usable, pinned NDK exists and set the vars above.
provision_ndk() {
  NDK_ROOT="${ANDROID_NDK_HOME:-$WORK_ROOT/android-ndk-$NDK_VERSION}"
  mkdir -p "$WORK_ROOT"

  if [ ! -d "$NDK_ROOT" ]; then
    log "downloading Android NDK $NDK_VERSION (large; cached in $WORK_ROOT)"
    local zip="$WORK_ROOT/android-ndk-$NDK_VERSION-linux.zip"
    if [ ! -f "$zip" ]; then
      curl -fL --retry 3 -o "$zip.part" "$NDK_ZIP_URL" \
        || die "NDK download failed: $NDK_ZIP_URL" \
               "Check network access, or set ANDROID_NDK_HOME to a local NDK."
      mv "$zip.part" "$zip"
    fi

    local got_bytes got_sha
    got_bytes="$(wc -c < "$zip" | tr -d ' ')"
    if [ -n "${NDK_ZIP_BYTES:-}" ] && [ "$got_bytes" != "$NDK_ZIP_BYTES" ]; then
      die "NDK archive size mismatch: got $got_bytes bytes, BASELINE.env says $NDK_ZIP_BYTES" \
          "The download is truncated, or Google republished the archive." \
          "Delete $zip and retry; if it persists, re-verify the pin."
    fi
    got_sha="$(sha256_of "$zip")"
    if [ -n "${NDK_SHA256:-}" ]; then
      [ "$got_sha" = "$NDK_SHA256" ] || die \
          "NDK sha256 mismatch" "expected $NDK_SHA256" "got      $got_sha"
      ok "NDK sha256 matches the pin"
    else
      warn "NDK_SHA256 is empty in config/BASELINE.env, so the archive hash is NOT enforced."
      warn "Computed sha256: $got_sha"
      warn "Paste that into NDK_SHA256 in config/BASELINE.env and commit it to make the pin real."
    fi
    NDK_ACTUAL_SHA256="$got_sha"

    log "extracting NDK"
    unzip -q "$zip" -d "$WORK_ROOT"
    [ -d "$NDK_ROOT" ] || die "NDK extracted but $NDK_ROOT is missing" \
        "The archive layout changed; inspect $WORK_ROOT."
  else
    NDK_ACTUAL_SHA256="${NDK_SHA256:-not-recomputed(cached)}"
  fi

  # Assert the extracted NDK really is the pinned revision.
  local props="$NDK_ROOT/source.properties"
  [ -f "$props" ] || die "no $props - is $NDK_ROOT really an NDK?"
  NDK_REVISION="$(awk -F'= *' '/^Pkg.Revision/{print $2}' "$props" | tr -d ' \r')"
  local major="${NDK_VERSION#r}"; major="${major%%[a-z]*}"
  case "$NDK_REVISION" in
    "$major".*) ok "NDK Pkg.Revision $NDK_REVISION matches pinned $NDK_VERSION" ;;
    *) die "NDK revision mismatch: source.properties says $NDK_REVISION, BASELINE.env pins $NDK_VERSION" \
           "Set ANDROID_NDK_HOME to the correct NDK, or update NDK_VERSION." ;;
  esac

  NDK_BIN="$NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/bin"
  [ -d "$NDK_BIN" ] || die "NDK toolchain bin dir not found: $NDK_BIN" \
      "Only the linux-x86_64 NDK host build is supported by this script."

  # Plain clang plus an explicit --target, not the per-API wrapper script: the
  # wrappers are an NDK convenience that may not survive future NDKs, and clang
  # itself always exists (REVIEW.md R1-15). The cross file uses the same form.
  CC_BIN="$NDK_BIN/clang"
  [ -x "$CC_BIN" ] || die "cross compiler not found or not executable: $CC_BIN" \
      "Expected the NDK's clang there. Check ANDROID_NDK_HOME, or that this is" \
      "a linux-x86_64 NDK host build."
  CLANG_VERSION="$("$CC_BIN" --version 2>/dev/null | head -1)"

  # Confirm this clang accepts the pinned triple, so a wrong
  # PLATFORM_SDK_VERSION fails here rather than deep inside meson.
  "$CC_BIN" --target="$CLANG_TRIPLE" -E -x c /dev/null >/dev/null 2>&1 || die \
      "this NDK's clang does not accept --target=$CLANG_TRIPLE" \
      "PLATFORM_SDK_VERSION is $PLATFORM_SDK_VERSION and CLANG_TRIPLE is" \
      "'$CLANG_TRIPLE'. Check that this NDK supports that API level."
  ok "cross cc: $CLANG_VERSION (--target=$CLANG_TRIPLE accepted)"
}
