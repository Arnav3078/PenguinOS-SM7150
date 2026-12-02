#!/usr/bin/env bash
set -euo pipefail

# One-shot build script for dedicated x86_64 ROM build servers (e.g., ServerHive)
# Usage: bash scripts/build_on_server.sh [userdebug|user] [skip_sync=0|1] [gms=1|0]

BUILD_TYPE="${1:-userdebug}"
SKIP_SYNC="${2:-0}"
BUILD_GMS="${3:-${BUILD_GMS:-1}}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AOSP_DIR="${AOSP_DIR:-$HOME/penguinos}"
CCACHE_DIR="${CCACHE_DIR:-$HOME/.ccache_penguinos}"
JOBS="${JOBS:-$(nproc)}"

echo "=== Server Environment ==="
ulimit -n 65536 2>/dev/null || ulimit -n 16384 2>/dev/null || true
uname -a
nproc
free -h
df -h "$HOME"

# Ensure repo tool and ARM32 cross-compile aliases exist
mkdir -p "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v repo >/dev/null 2>&1; then
    curl -fsSL https://storage.googleapis.com/git-repo-downloads/repo -o "$HOME/.local/bin/repo"
    chmod a+x "$HOME/.local/bin/repo"
fi
if ! command -v arm-linux-gnueabi-gcc >/dev/null 2>&1 && command -v arm-none-eabi-gcc >/dev/null 2>&1; then
    for tool in /usr/bin/arm-none-eabi-*; do
        base="$(basename "$tool")"
        ln -sf "$tool" "$HOME/.local/bin/${base/arm-none-eabi-/arm-linux-gnueabi-}"
    done
fi

# Ensure git identity & LFS
git config --global user.name "${GIT_USER_NAME:-PenguinOS Builder}" >/dev/null 2>&1 || true
git config --global user.email "${GIT_USER_EMAIL:-builder@penguinos.local}" >/dev/null 2>&1 || true
git config --global color.ui false
git lfs install >/dev/null 2>&1 || true

mkdir -p "$AOSP_DIR"
cd "$AOSP_DIR"

if [ "$SKIP_SYNC" != "1" ]; then
    echo "=== Initializing & Syncing Project-PenguinOS (celerity) + M51 manifest ==="
    repo init -u https://github.com/Project-PenguinOS/manifest -b celerity -p linux --depth=1 --git-lfs
    mkdir -p .repo/local_manifests
    cp "$REPO_ROOT/local_manifests/m51.xml" .repo/local_manifests/m51.xml
    if command -v xmllint >/dev/null 2>&1; then
        xmllint --noout .repo/local_manifests/m51.xml
    fi

    export GIT_TERMINAL_PROMPT=0
    export GIT_HTTP_LOW_SPEED_LIMIT=1000
    export GIT_HTTP_LOW_SPEED_TIME=60
    repo sync -c --no-tags --no-clone-bundle --optimized-fetch --force-sync -j"$JOBS" || \
        repo sync -c --no-tags --no-clone-bundle --optimized-fetch --force-sync -j8
fi

echo "=== Copying device/samsung/m51 & applying PenguinOS + A17 BPF patches ==="
rm -rf "$AOSP_DIR/device/samsung/m51"
cp -r "$REPO_ROOT/device/samsung/m51" "$AOSP_DIR/device/samsung/m51"
bash "$REPO_ROOT/scripts/apply_patches.sh" "$AOSP_DIR"

echo "=== Configuring ccache ==="
if command -v ccache >/dev/null 2>&1; then
    export USE_CCACHE=1
    export CCACHE_EXEC="$(command -v ccache)"
    export CCACHE_DIR="$CCACHE_DIR"
    mkdir -p "$CCACHE_DIR"
    ccache -M 50G
    ccache -s
fi

echo "=== Verifying Kati/Soong parsing (m nothing) ==="
if [ "$BUILD_GMS" = "1" ]; then
    export TARGET_DISABLES_GMS=false
    GMS_FLAG="-g"
    GMS_LABEL="Full GMS/GApps"
else
    export TARGET_DISABLES_GMS=true
    GMS_FLAG="-l"
    GMS_LABEL="Vanilla"
fi
set +u
source build/envsetup.sh
lunch "aospa_m51-${BUILD_TYPE}"
m nothing

echo "=== Building $GMS_LABEL PenguinOS A17 for Galaxy M51 ($BUILD_TYPE) ==="
./rom-build.sh "$GMS_FLAG" -t "$BUILD_TYPE" -j"$JOBS" m51

OUT_PROD="$AOSP_DIR/out/target/product/m51"
WEB_DIR="/var/www/html/$USER/penguinos-m51"
if [ -d "/var/www/html" ]; then
    mkdir -p "$WEB_DIR" 2>/dev/null || true
    if [ -w "$WEB_DIR" ]; then
        echo "=== Publishing ROM & images to $WEB_DIR ==="
        find "$OUT_PROD" -maxdepth 1 -type f -name "*.zip" ! -name "*target_files*" -exec cp -v {} "$WEB_DIR/" \;
        for img in boot.img dtbo.img vbmeta.img; do
            [ -f "$OUT_PROD/$img" ] && cp -v "$OUT_PROD/$img" "$WEB_DIR/"
        done
        ls -lh "$WEB_DIR"
    fi
fi

echo "=== BUILD COMPLETE ==="
ls -lh "$OUT_PROD"/*.zip "$OUT_PROD"/*.img 2>/dev/null || true
