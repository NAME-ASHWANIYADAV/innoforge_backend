#!/bin/bash
# Oracle: apply the reference implementation to the working directory.
set -euo pipefail
cd /app
git apply /solution/patch.diff
