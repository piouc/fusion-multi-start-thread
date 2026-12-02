#!/bin/sh
set -e
SRC="$(cd "$(dirname "$0")" && pwd)/MultiStartThread"
DST_DIR="$HOME/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns"
DST="$DST_DIR/MultiStartThread"
mkdir -p "$DST_DIR"
if [ -e "$DST" ] && [ ! -L "$DST" ]; then
  echo "$DST already exists and is not a symlink. Remove it and run again." >&2
  exit 1
fi
ln -sfn "$SRC" "$DST"
echo "Linked: $DST -> $SRC"
echo "In Fusion, open Utilities > Add-Ins > Scripts and Add-Ins, select MultiStartThread and click Run (check 'Run on Startup')."
