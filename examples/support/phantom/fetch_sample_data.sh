#!/usr/bin/env bash
# Pull the two small synthetic NIfTI volumes from Olivia's branch into ./data.
# Not committed here: 15 MB of binaries stay out of history. Writes to examples/data/.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p data
for f in hippo_shifted multi_region_mask; do
  git show "origin/add-cornerstone-viewer:vite-react-cornerstone3d/public/$f.nii" > "data/$f.nii"
done
ls -l data
