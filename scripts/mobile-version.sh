#!/usr/bin/env bash
# Derive the temporary 0.x mobile version and Android version code from a
# repository release tag. Prints MOBILE_VERSION and MOBILE_VERSION_CODE.
set -euo pipefail

raw="${1:-}"
version="${raw#v}"

if [[ ! "$version" =~ ^([0-9]+)\.([0-9]+)\.([0-9]+)([-+].*)?$ ]]; then
  echo "error: expected a semantic version such as 2.43.2, got: ${raw:-<empty>}" >&2
  exit 1
fi

major="${BASH_REMATCH[1]}"
minor="${BASH_REMATCH[2]}"
patch="${BASH_REMATCH[3]}"

echo "MOBILE_VERSION=0.${minor}.${patch}"
echo "MOBILE_VERSION_CODE=$((major * 1000000 + minor * 1000 + patch))"
