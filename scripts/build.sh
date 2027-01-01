#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
compiler="${BLOOD_BIN:-$PWD/.toolchains/0.0.30/blood}"
version=$("$compiler" --version)
case "$version" in
  "blood 0.0.29 "*|"blood 0.0.30 "*) ;;
  *) echo "Unsupported Blood compiler: $version" >&2; exit 2;;
esac
if [[ -z ${BLOOD_CC:-} ]]; then
  BLOOD_CC=$(command -v clang-19 || command -v clang) || { echo "Clang is required (tested with Clang 19)." >&2; exit 2; }
  export BLOOD_CC
fi
mkdir -p build
"$compiler" --db "$PWD/build/store-$(echo "$version" | cut -d' ' -f2)" build --offline -o build/blood-sarif
