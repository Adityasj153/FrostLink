#!/usr/bin/env bash
# Roll back FrostLink staging to a previous known-good Git commit SHA.
# Never removes the PostgreSQL persistent volume.
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "Usage: $0 <PREVIOUS_COMMIT_SHA>" >&2
  exit 1
fi

TARGET_SHA="$1"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Rolling back FrostLink staging to ${TARGET_SHA} (PostgreSQL volume preserved)..."
exec "${SCRIPT_DIR}/deploy_staging.sh" "$TARGET_SHA"
