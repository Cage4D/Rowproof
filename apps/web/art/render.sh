#!/bin/sh
# Regenerate the artwork offline. Requires a C++17 compiler, pkg-config, libwebp and FFmpeg with libx264.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if [ "$(uname -s)" = Darwin ] && [ -z "${SDKROOT:-}" ]; then
  SDKROOT=$(xcrun --sdk macosx --show-sdk-path)
  export SDKROOT
fi
${CXX:-c++} -std=c++17 -O3 -pthread -Wall -Wextra art/render.cpp $(pkg-config --cflags --libs libwebp) -o "$tmp/render"
for scene in orbit rows; do
  "$tmp/render" "$scene" "$tmp/$scene.webp" 1024 3
  "$tmp/render" "$scene" "$tmp/$scene-small.webp" 320 3
done
"$tmp/render" prism "$tmp/prism.webp" 700 2
"$tmp/render" strands "$tmp/strands.webp" 900 2
"$tmp/render" vortex "$tmp/vortex.webp" 880 2
mv "$tmp"/*.webp public/art/

${CXX:-c++} -std=c++17 -O3 -Wall -Wextra art/mark.cpp -o "$tmp/mark"
"$tmp/mark" "$tmp/rowproof.svg" > "$tmp/frames.rgb"
ffmpeg -v error -f rawvideo -pixel_format rgb24 -video_size 288x288 -framerate 60 -i "$tmp/frames.rgb" \
  -c:v libx264 -crf 16 -pix_fmt yuv420p -movflags +faststart "$tmp/rowproof-spin.mp4" \
  -frames:v 1 -q:v 2 "$tmp/rowproof-silver.jpg"
mv "$tmp/rowproof.svg" public/
mv "$tmp/rowproof-spin.mp4" "$tmp/rowproof-silver.jpg" public/art/
