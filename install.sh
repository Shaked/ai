#!/bin/sh
set -eu
SKIP=dispatcher-board
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
git clone --quiet --depth 1 --branch main https://github.com/Shaked/ai.git "$scratch/ai"
python3 "$scratch/ai/scripts/install.py" shaked-stack "$SKIP"
