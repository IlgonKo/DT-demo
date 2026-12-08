#!/usr/bin/env bash
set -euo pipefail

if [[ "${1:-}" == --help || "${1:-}" == -h ]]; then
    echo 'Usage: bash scripts/docker/linux/rebuild.sh [--pendant | --second-pendant]'
    exit 0
fi

exec bash "$(dirname -- "${BASH_SOURCE[0]}")/start.sh" --build "$@"
