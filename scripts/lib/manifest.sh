#!/usr/bin/env bash
# thorip build-manifest writer. Sourced by scripts/build.sh; not standalone.
#
# Split out of build.sh to keep that file under the 500-line project limit.
#
# The manifest records HOW an artifact was built and contains NO performance
# data. Every measurement reported against a build must cite the sha256 it
# prints (PLAN section 6.6).

# write_manifest <path> — emit the build manifest. Reads the caller's locals.
write_manifest() {
  local manifest="$1"
  {
    echo "thorip build manifest"
    echo "generated            : $(utc_now)"
    echo "build label          : $BUILD_LABEL"
    echo "mode                 : $MODE"
    if [ "$INCREMENTAL" = 1 ]; then
      echo "reproducible         : NO - NOT A CLEAN BUILD (--incremental was used)"
      echo "                       Do not cite this build in a measurement report"
      echo "                       without saying so: the tree was not cleaned and"
      echo "                       the build directory was reused."
    else
      echo "reproducible         : clean build (git clean -qxdf, fresh build dir)"
    fi
    echo
    echo "[upstream]"
    echo "mesa remote          : $MESA_REMOTE"
    echo "mesa fetched from    : $MESA_FETCH_URL"
    echo "mesa commit          : $MESA_COMMIT"
    echo "mesa VERSION         : $TREE_VERSION"
    echo "mesa branch / tag    : ${MESA_BRANCH:-?} / ${MESA_TAG:-?}"
    echo "anchor blob          : $MESA_ANCHOR_PATH @ $ANCHOR_BLOB_ACTUAL"
    echo
    echo "[patches]"
    if [ "${#PATCH_LIST[@]}" -eq 0 ]; then
      echo "(none - unmodified upstream behaviour)"
    else
      local f
      for f in "${PATCH_LIST[@]}"; do
        printf '%s  %s\n' "$(sha256_of "$PATCHES_DIR/$f")" "$f"
      done
    fi
    echo
    echo "[toolchain]"
    echo "ndk version pinned   : $NDK_VERSION"
    echo "ndk Pkg.Revision     : $NDK_REVISION"
    echo "ndk archive sha256   : $NDK_ACTUAL_SHA256"
    echo "ndk sha256 enforced  : $([ -n "${NDK_SHA256:-}" ] && echo yes || echo 'NO - pin not yet recorded')"
    echo "clang                : $CLANG_VERSION"
    echo "clang triple         : $CLANG_TRIPLE"
    echo "platform sdk version : $PLATFORM_SDK_VERSION"
    echo "abi                  : $ANDROID_ABI"
    echo "meson                : $MESON_HAVE"
    echo "ninja                : $(ninja --version)"
    echo "python               : $("$PY" -c 'import platform;print(platform.python_version())')"
    echo
    echo "[meson flags]"
    printf '%s\n' "${MESON_ARGS[@]}"
    echo
    echo "[artifact]"
    echo "library              : $THORIP_LIBRARY_NAME"
    echo "sha256               : $SO_SHA"
    echo "size bytes           : $(wc -c < "$OUT_DIR/$THORIP_LIBRARY_NAME" | tr -d ' ')"
    echo
    echo "NOTE: this manifest records HOW the artifact was built. It contains no"
    echo "performance data. Any measurement reported against this build must cite"
    echo "the sha256 above (PLAN section 6.6)."
  } > "$manifest"
}
