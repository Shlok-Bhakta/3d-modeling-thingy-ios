#!/bin/bash
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

# Build, test, and run the iOS port on a local Mac.
#
# This follows the same steps as .github/workflows/ios-pr-preview.yml, for the
# simulator or the device, and keeps every build product outside the checkout.
# Run `build_files/ios/local_build.sh --help` for usage.

set -euo pipefail

usage() {
  cat <<'EOF'
Usage: build_files/ios/local_build.sh [options] STEP...

Steps, run in the order given:
  doctor      Check tools, Xcode, LFS files, and free space.
  fetch       Download the LFS assets and the lib/macos_arm64 libraries.
  deps        Build the iOS dependency prefix for --target (hours; cached).
  host-tools  Build makesdna, makesrna and the other native code generators.
  app         Configure and build Blender.app for --target.
  dev         Build the device app, then package DevBlender.
  release     Build the device app, then package 3D Modeling Thingy.
              Both use the same compiled app and cache, and can be installed
              side by side. They always build for the device.
  ipa         Package both unsigned IPAs from the built app (device target only).
  test        Run every unit test in build_files/ios/tests.
  smoke       Boot a temporary iPhone and iPad, run the render smoke test,
              then delete both simulators (simulator target only).
  ui          Run every simulator UI harness through simulator_ui_suite.py,
              each on a temporary simulator (simulator target only; hours).
  all         doctor fetch deps host-tools app, then ipa or smoke.

Options:
  --target simulator|device   Default: simulator.
  --jobs N                    Parallel compile jobs. Default: 4.
  --deps-jobs N               Parallel dependency jobs. Default: 3.
  --ui-case NAME              Run only this UI case; repeat for more. List the
                              cases with simulator_ui_suite.py --list.
  -h, --help                  Show this help.

Environment:
  BLENDER_IOS_ROOT   Build root. Default: /Users/Shared/blender-ios
                     Downloads, host tools and ccache are shared; each target
                     gets its own deps, app build and release folders.
  JAVA_HOME          JDK 17 or newer for Maestro. Default: ~/.local/opt/jdk,
                     then /usr/libexec/java_home.

The app lands in $BLENDER_IOS_ROOT/<target>/app-build/bin/Blender.app.
EOF
}

target=simulator
jobs=4
deps_jobs=3
steps=()
ui_cases=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) target="$2"; shift 2 ;;
    --target=*) target="${1#*=}"; shift ;;
    --jobs) jobs="$2"; shift 2 ;;
    --jobs=*) jobs="${1#*=}"; shift ;;
    --deps-jobs) deps_jobs="$2"; shift 2 ;;
    --deps-jobs=*) deps_jobs="${1#*=}"; shift ;;
    --ui-case) ui_cases+=("$2"); shift 2 ;;
    --ui-case=*) ui_cases+=("${1#*=}"); shift ;;
    -h|--help) usage; exit 0 ;;
    -*) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    *) steps+=("$1"); shift ;;
  esac
done
[[ ${#steps[@]} -gt 0 ]] || { usage >&2; exit 2; }
for step in "${steps[@]}"; do
  case "$step" in
    dev|release) target=device ;;
    doctor|fetch|deps|host-tools|app|ipa|test|smoke|ui|all) ;;
    *) echo "unknown step: $step (see --help)" >&2; exit 2 ;;
  esac
done

case "$target" in
  simulator) sdk=iphonesimulator; apple_target=ios-simulator; profile=blender_ios_sim.cmake ;;
  device) sdk=iphoneos; apple_target=ios; profile=blender_ios_device.cmake ;;
  *) echo "--target must be simulator or device" >&2; exit 2 ;;
esac

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$source_dir"

if [[ -x /opt/homebrew/bin/brew ]]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi
for tool in bison flex; do
  prefix="$(brew --prefix "$tool" 2>/dev/null || true)"
  [[ -n "$prefix" && -d "$prefix/bin" ]] && PATH="$prefix/bin:$PATH"
done
libtool_prefix="$(brew --prefix libtool 2>/dev/null || true)"
[[ -n "$libtool_prefix" && -d "$libtool_prefix/libexec/gnubin" ]] && PATH="$libtool_prefix/libexec/gnubin:$PATH"
[[ -d "$HOME/.local/bin" ]] && PATH="$HOME/.local/bin:$PATH"
export PATH

# Maestro, which drives the UI suite, needs Java 17 or newer.
if [[ -z "${JAVA_HOME:-}" ]]; then
  if [[ -x "$HOME/.local/opt/jdk/bin/java" ]]; then
    JAVA_HOME="$HOME/.local/opt/jdk"
  else
    JAVA_HOME="$(/usr/libexec/java_home -v 17+ 2>/dev/null || true)"
  fi
fi
if [[ -n "$JAVA_HOME" ]]; then export JAVA_HOME; else unset JAVA_HOME; fi

root="${BLENDER_IOS_ROOT:-/Users/Shared/blender-ios}"
target_root="$root/$target"
deps_build="$target_root/deps-build"
deps_install="$target_root/deps-install"
deps_packages="$target_root/packages"
app_build="$target_root/app-build"
release_dir="$target_root/release"
downloads="$root/downloads"
host_build="$root/host-build"
host_install="$root/host-install"

export CCACHE_DIR="$root/ccache"
export CCACHE_BASEDIR="$source_dir"
export CCACHE_COMPILERCHECK=content
export CCACHE_NOHASHDIR=true
export CCACHE_COMPRESS=true
export GIT_LFS_SKIP_SMUDGE=1

python="$(command -v python3.13 || true)"
log() { printf '\n== %s %s\n' "$(date '+%H:%M:%S')" "$*"; }
die() { echo "error: $*" >&2; exit 1; }

metal_toolchain() {
  if [[ -z "${TOOLCHAINS:-}" ]]; then
    TOOLCHAINS="$(xcodebuild -showComponent MetalToolchain 2>/dev/null | awk -F': ' '/Toolchain Identifier/ { print $2 }')"
    export TOOLCHAINS
  fi
}

step_doctor() {
  log "doctor ($target)"
  local failed=0 tool
  check() { if eval "$2" >/dev/null 2>&1; then echo "  ok    $1"; else echo "  FAIL  $1${3:+: $3}"; failed=1; fi; }
  for tool in cmake ninja ccache meson autoconf automake bison flex yasm dos2unix pkgconf git-lfs; do
    check "$tool" "command -v $tool" "brew install $tool"
  done
  check "python3.13" "[[ -n '$python' ]]" "brew install python@3.13"
  check "Xcode selected" "xcode-select -p | grep -q Xcode.app" "sudo xcode-select -s /Applications/Xcode.app"
  check "$sdk SDK" "xcrun --sdk $sdk --show-sdk-path" "xcodebuild -downloadPlatform iOS"
  check "Metal toolchain" "xcodebuild -showComponent MetalToolchain | grep -q 'Status: installed'" "xcodebuild -downloadComponent MetalToolchain"
  if [[ "$target" == simulator ]]; then
    check "iOS simulator runtime" "xcrun simctl list runtimes | grep -q '^iOS'" "xcodebuild -downloadPlatform iOS"
    check "maestro" "command -v maestro" "brew install mobile-dev-inc/tap/maestro"
    check "Java 17+ for Maestro" "[[ -n '${JAVA_HOME:-}' ]] && '${JAVA_HOME:-}/bin/java' -version" "see Local Mac build in docs/ios/HANDOFF.md"
  fi
  check "LFS assets hydrated" "! git lfs ls-files -I 'release/datafiles/**' | grep -q ' - '" "$0 fetch"
  check "lib/macos_arm64 present" "test -d lib/macos_arm64/python" "$0 fetch"
  mkdir -p "$root"
  local free_gib
  free_gib="$(df -g "$root" | awk 'NR==2 { print $4 }')"
  check "free space ${free_gib} GiB (need 40)" "[[ $free_gib -ge 40 ]]"
  [[ -x "$host_install/makesdna" ]] && echo "  ok    host tools built" || echo "  todo  host tools ($0 host-tools)"
  [[ -f "$deps_install/python/Python.framework/Python" ]] && echo "  ok    $target deps built" || echo "  todo  $target deps ($0 --target $target deps)"
  [[ -d "$app_build/bin/Blender.app" ]] && echo "  ok    $target app built" || echo "  todo  $target app ($0 --target $target app)"
  if [[ $failed -ne 0 ]]; then echo "doctor found problems" >&2; return 1; fi
}

step_fetch() {
  log "fetch LFS assets"
  git lfs install --local >/dev/null
  git remote get-url blender-lfs >/dev/null 2>&1 \
    || git remote add blender-lfs https://projects.blender.org/blender/blender.git
  git config remote.blender-lfs.lfsurl https://projects.blender.org/blender/blender.git/info/lfs
  git lfs pull blender-lfs \
    --include="assets/**,release/datafiles/**,release/ios/**,scripts/**" --exclude=""
  log "fetch lib/macos_arm64"
  git -c submodule.lib/macos_arm64.update=checkout submodule update --init --depth 1 lib/macos_arm64
  git -C lib/macos_arm64 lfs pull origin
  # The port-map audit and doctor compare against these upstream releases.
  log "fetch upstream release tags"
  git fetch --filter=blob:none --no-tags blender-lfs \
    refs/tags/v5.1.2:refs/tags/v5.1.2 refs/tags/v5.2.0:refs/tags/v5.2.0
}

step_deps() {
  [[ -n "$python" ]] || die "python3.13 is required (brew install python@3.13)"
  metal_toolchain
  log "deps ($target) -> $deps_install"
  mkdir -p "$deps_build" "$deps_install" "$downloads" "$deps_packages"
  cmake \
    -S build_files/ios/build_environment \
    -B "$deps_build" \
    -G Ninja \
    -DAPPLE_TARGET_DEVICE="$apple_target" \
    -DCMAKE_SYSTEM_NAME=iOS \
    -DCMAKE_OSX_SYSROOT="$(xcrun --sdk "$sdk" --show-sdk-path)" \
    -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=18.0 \
    -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY \
    -DBLENDER_IOS_BUILD_PYTHON="$python" \
    -DPACKAGE_USE_UPSTREAM_SOURCES=OFF \
    "-DBLENDER_DEPENDENCY_DOWNLOADS=ZLIB;PNG;JPEG;OPENEXR;OPENSUBDIV;FREETYPE;OPENCOLORIO;MINIZIPNG;OPENIMAGEIO;TIFF;PYTHON;TBB;ZSTANDARD;NUMPY;OPENJPEG;WEBP;YAMLCPP;EXPAT;PUGIXML;BZIP2;FFI;LZMA;SSL;SQLITE;ZSTD;BROTLI;FMT;ROBINMAP;IMATH;PYSTRING;DEFLATE;OPENJPH;EIGEN;OPENAL;BLOSC;ALEMBIC;OIDN;OPENVDB;FFTW;SNDFILE;FLAC;OGG;VORBIS;THEORA;VPX;OPUS;LAME;FFMPEG;GMP;HARU;MANIFOLD;RUBBERBAND;MATERIALX;ABSEIL;CERES;DRACO;MESHOPTIMIZER;POTRACE;EMBREE;OPENPGL;USD;KTX;OPENTIMELINEIO;RAPIDJSON" \
    -DDOWNLOAD_DIR="$downloads" \
    -DPACKAGE_DIR="$deps_packages" \
    -DHARVEST_TARGET="$deps_install" \
    -DMAKE_THREADS="$deps_jobs"
  cmake --build "$deps_build" --parallel "$deps_jobs" --target \
    external_alembic external_ceres external_draco external_embree external_eigen \
    external_fftw external_ffmpeg external_freetype external_gmp external_haru \
    external_ktx external_manifold external_materialx external_meshoptimizer \
    external_numpy external_openal external_openimagedenoise external_openimageio \
    external_opensubdiv external_opentimelineio external_openpgl external_openvdb \
    external_potrace external_rubberband external_sndfile external_tbb external_usd \
    external_zstandard
  "$python" build_files/ios/audit.py abi "$deps_build/Release" --target "ios-$target" --arch arm64
}

step_host_tools() {
  [[ -d lib/macos_arm64/python ]] || die "lib/macos_arm64 is missing; run the fetch step"
  log "host tools -> $host_install"
  cmake \
    -S . \
    -B "$host_build" \
    -G Ninja \
    -C build_files/cmake/config/blender_ios_host_tools.cmake \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_OSX_ARCHITECTURES=arm64
  cmake --build "$host_build" --parallel "$jobs" --target \
    makesdna makesrna datatoc msgfmt shader_tool
  mkdir -p "$host_install"
  local tool
  for tool in makesdna makesrna makesrna.features datatoc msgfmt shader_tool; do
    cp "$host_build/bin/$tool" "$host_install/$tool"
  done
  "${python:-python3}" build_files/ios/bundle_host_tool_runtime.py \
    --library-root lib/macos_arm64 \
    --destination "$host_install/lib" \
    "$host_install/makesdna" "$host_install/makesrna" "$host_install/datatoc" \
    "$host_install/msgfmt" "$host_install/shader_tool"
}

step_app() {
  [[ -x "$host_install/makesdna" ]] || die "host tools are missing; run the host-tools step"
  [[ -f "$deps_install/python/Python.framework/Python" ]] || die "$target deps are missing; run the deps step"
  metal_toolchain
  log "app ($target) -> $app_build"
  export DYLD_LIBRARY_PATH="$host_install/lib${DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}"
  ccache --set-config=max_size=8G >/dev/null
  ccache --zero-stats >/dev/null
  cmake \
    -S . \
    -B "$app_build" \
    -G Ninja \
    -C "build_files/cmake/config/$profile" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_SYSTEM_NAME=iOS \
    -DCMAKE_OSX_SYSROOT="$(xcrun --sdk "$sdk" --show-sdk-path)" \
    -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=18.0 \
    -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY \
    -DCMAKE_C_COMPILER_LAUNCHER=ccache \
    -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
    -DIOS_HOST_TOOLS_DIR="$host_install" \
    -DLIBDIR="$deps_build/Release"
  cmake --build "$app_build" --parallel "$jobs" --target install
  ccache --show-stats | head -8
  "${python:-python3}" build_files/ios/audit_build_features.py \
    "$app_build/bin/Blender.app/Blender" --require-opensubdiv
  echo "app: $app_build/bin/Blender.app"
}

package_ipa() {
  [[ "$target" == device ]] || die "the ipa step needs --target device"
  local ipa="$release_dir/$1-unsigned.ipa"
  shift
  log "ipa -> $ipa"
  mkdir -p "$release_dir"
  "${python:-python3}" build_files/ios/package_sideload_ipa.py \
    "$app_build/bin/Blender.app" "$ipa" --staging-root "$release_dir/staging" "$@"
  rm -rf "$release_dir/staging"
  unzip -tq "$ipa"
  echo "ipa: $ipa"
  echo "sha256: $(shasum -a 256 "$ipa" | cut -d' ' -f1)"
}

package_dev() { package_ipa DevBlender; }
package_release() { package_ipa 3D-Modeling-Thingy --release; }
step_ipa() { package_dev; package_release; }

step_test() {
  [[ -n "$python" ]] || die "python3.13 is required (brew install python@3.13)"
  log "unit tests"
  # Without this, the file-access runtime test uses lib/macos_arm64/fmt/include.
  if [[ -z "${FMT_INCLUDE_DIR:-}" && -d "$deps_install/fmt/include" ]]; then
    export FMT_INCLUDE_DIR="$deps_install/fmt/include"
  fi
  DEPS_INSTALL="$deps_install" \
    "$python" -m unittest discover -s build_files/ios/tests -p 'test_*.py'
}

latest_runtime() {
  xcrun simctl list -j runtimes | "${python:-python3}" -c '
import json, sys
runtimes = [r for r in json.load(sys.stdin)["runtimes"] if r["platform"] == "iOS" and r["isAvailable"]]
runtime = max(runtimes, key=lambda r: [int(p) for p in r["version"].split(".")])
iphone = [d for d in runtime["supportedDeviceTypes"] if d["productFamily"] == "iPhone"]
ipad = [d for d in runtime["supportedDeviceTypes"] if d["productFamily"] == "iPad"]
print(runtime["identifier"], iphone[-1]["identifier"], ipad[-1]["identifier"])'
}

step_smoke() {
  [[ "$target" == simulator ]] || die "the smoke step needs --target simulator"
  local app="$app_build/bin/Blender.app"
  [[ -d "$app" ]] || die "no simulator app at $app; run the app step"
  log "render smoke on temporary simulators"
  local runtime iphone_type ipad_type iphone ipad status=0
  read -r runtime iphone_type ipad_type < <(latest_runtime)
  iphone="$(xcrun simctl create blender-smoke-iphone "$iphone_type" "$runtime")"
  ipad="$(xcrun simctl create blender-smoke-ipad "$ipad_type" "$runtime")"
  trap 'xcrun simctl shutdown '"$iphone"' '"$ipad"' >/dev/null 2>&1 || true; xcrun simctl delete '"$iphone"' '"$ipad"' >/dev/null 2>&1 || true' EXIT
  xcrun simctl boot "$iphone"
  xcrun simctl boot "$ipad"
  xcrun simctl bootstatus "$iphone" -b >/dev/null
  xcrun simctl bootstatus "$ipad" -b >/dev/null
  "${python:-python3}" build_files/ios/simulator_render_smoke.py \
    --app "$app" --device "$iphone" --device "$ipad" || status=$?
  return $status
}

step_ui() {
  [[ "$target" == simulator ]] || die "the ui step needs --target simulator"
  local app="$app_build/bin/Blender.app"
  [[ -d "$app" ]] || die "no simulator app at $app; run the app step"
  command -v maestro >/dev/null || die "maestro is required (brew install mobile-dev-inc/tap/maestro)"
  [[ -n "${JAVA_HOME:-}" ]] || die "Maestro needs Java 17 or newer; see Local Mac build in docs/ios/HANDOFF.md"
  local output case_name
  local only=()
  output="$root/ui/$(date '+%Y%m%d-%H%M%S')"
  for case_name in ${ui_cases[@]+"${ui_cases[@]}"}; do only+=(--only "$case_name"); done
  log "UI suite on temporary simulators -> $output"
  "${python:-python3}" build_files/ios/simulator_ui_suite.py \
    --app "$app" --output "$output" ${only[@]+"${only[@]}"}
}

for step in "${steps[@]}"; do
  case "$step" in
    doctor) step_doctor ;;
    fetch) step_fetch ;;
    deps) step_deps ;;
    host-tools) step_host_tools ;;
    app) step_app ;;
    dev) step_app; package_dev ;;
    release) step_app; package_release ;;
    ipa) step_ipa ;;
    test) step_test ;;
    smoke) step_smoke ;;
    ui) step_ui ;;
    all)
      step_doctor || true
      step_fetch
      step_deps
      step_host_tools
      step_app
      if [[ "$target" == device ]]; then step_ipa; else step_smoke; fi
      ;;
  esac
done
