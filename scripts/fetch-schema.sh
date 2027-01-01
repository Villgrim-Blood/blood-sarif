#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build
tmp=$(mktemp "$PWD/build/sarif-schema.XXXXXX")
trap 'rm -f "$tmp"' EXIT
curl --fail --location --proto '=https' --tlsv1.2 --max-time 90 -o "$tmp" \
  'https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json'
printf '%s  %s\n' 'c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e' "$tmp" | sha256sum --check -
mv "$tmp" build/sarif-schema.json
