# thorip reproducible build container.
#
#   docker build -f scripts/Dockerfile -t thorip:pinned scripts/
#   docker run --rm -v "$PWD":/repo -w /repo thorip:pinned scripts/build.sh
#
# The base image is pinned BY DIGEST, not by tag, so `debian:trixie-slim` moving
# under us cannot silently change the toolchain. The digest below is recorded in
# config/BASELINE.env as DOCKER_BASE_DIGEST and was resolved from the Docker Hub
# registry API at pin time.
#
# Keep this in sync with config/BASELINE.env. tests/test_pins.py asserts that
# the digest and the pinned tool versions here match BASELINE.env, so a drift
# between the two files fails the test suite rather than producing two different
# toolchains.
FROM debian:trixie-slim@sha256:020c0d20b9880058cbe785a9db107156c3c75c2ac944a6aa7ab59f2add76a7bd

# meson/ninja come from pip, not apt, so the versions are pinned independently
# of whatever Debian ships. Mesa 26.2 requires meson >= 1.4.0.
ARG MESON_VERSION=1.9.1
ARG NINJA_VERSION=1.13.1
ARG MAKO_VERSION=1.3.10
ARG PYYAML_VERSION=6.0.3
ARG PACKAGING_VERSION=25.0

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    LC_ALL=C.UTF-8

# bindgen/rust are NOT installed: this build sets -Dgallium-drivers= and only
# builds the freedreno Vulkan driver, which needs no Rust.
RUN set -eux; \
    apt-get update; \
    apt-get install --no-install-recommends -y \
        ca-certificates \
        curl \
        git \
        pkg-config \
        python3 \
        python3-pip \
        python3-venv \
        unzip \
        zip \
        xz-utils \
        bzip2 \
        file \
        bison \
        flex \
        libxml2-utils \
    ; \
    rm -rf /var/lib/apt/lists/*

# A venv keeps pip out of the system site-packages (Debian PEP 668).
ENV VIRTUAL_ENV=/opt/thorip-venv
RUN python3 -m venv "$VIRTUAL_ENV"
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

RUN set -eux; \
    pip install --no-cache-dir \
        "meson==${MESON_VERSION}" \
        "ninja==${NINJA_VERSION}" \
        "mako==${MAKO_VERSION}" \
        "pyyaml==${PYYAML_VERSION}" \
        "packaging==${PACKAGING_VERSION}" \
    ; \
    meson --version; ninja --version; python3 -c 'import mako, yaml; print("mako", mako.__version__)'

# Cache the NDK and the Mesa clone outside the repo bind-mount by default, so a
# `docker run --rm` does not re-download 747 MiB every time when the caller
# mounts a named volume at /thorip-work.
ENV THORIP_WORK=/thorip-work
VOLUME /thorip-work
RUN mkdir -p /thorip-work

# git refuses to operate on a bind-mounted repo owned by another uid otherwise.
RUN git config --system --add safe.directory '*'

WORKDIR /repo
ENTRYPOINT ["/bin/bash"]
CMD ["scripts/build.sh"]
