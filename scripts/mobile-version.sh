#!/usr/bin/env bash
# Map repository v2 releases into a reserved range for the temporary mobile app.
set -euo pipefail

raw="${1:-}"
version="${raw#v}"
if [[ ! "$version" =~ ^2\.([0-9]+)\.([0-9]+)(-rc\.([0-9]+))?$ ]]; then
  echo "error: expected a v2 release or numbered rc tag, got: ${raw:-<empty>}" >&2
  exit 1
fi
minor=$((10#${BASH_REMATCH[1]}))
patch=$((10#${BASH_REMATCH[2]}))
suffix="${BASH_REMATCH[3]}"
rc="${BASH_REMATCH[4]}"
if (( minor > 999 || patch > 99 )); then
  echo "error: mobile version exceeds the reserved temporary range" >&2
  exit 1
fi
stage=99
if [[ -n "$suffix" ]]; then
  stage=$((10#$rc))
  if (( stage < 1 || stage > 98 )); then
    echo "error: release candidate number must be between 1 and 98" >&2
    exit 1
  fi
fi

echo "MOBILE_VERSION=0.${minor}.${patch}${suffix}"
echo "MOBILE_VERSION_CODE=$((1000000 + minor * 10000 + patch * 100 + stage))"
