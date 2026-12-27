#!/usr/bin/env bash
# usage: build_snap.sh <output file>   (Intel + Apple silicon)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; T="$(mktemp -d)"
for arch in x86_64 arm64; do swiftc -O -swift-version 5 -target "$arch-apple-macos13.0" "$HERE/snap.swift" -o "$T/$arch"; done
lipo -create "$T/x86_64" "$T/arm64" -output "$1"
codesign --force --sign - "$1" 2>/dev/null
