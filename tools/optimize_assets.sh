#!/usr/bin/env bash
# Usage: tools/optimize_assets.sh <input.glb> <output.glb> [--lowpoly]
# Needs: npm i -g @gltf-transform/cli sharp   (free, no account)
# Meshopt keeps files small and decodes natively in three.js / drei (no decoder files to host).
set -euo pipefail
IN="$1"; OUT="$2"; SIMP="--simplify-error 0.002"
[ "${3:-}" = "--lowpoly" ] && SIMP="--simplify false"   # do not decimate already low-poly models
gltf-transform optimize "$IN" "$OUT" --compress meshopt --texture-compress webp --texture-size 1024 $SIMP
