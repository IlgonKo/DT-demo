#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
    --help|-h) echo 'Usage: bash scripts/docker/linux/stop.sh'; exit 0 ;;
esac
if [[ $# -ne 0 ]]; then
    echo 'Usage: bash scripts/docker/linux/stop.sh' >&2
    exit 2
fi

source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
"${compose[@]}" stop dt-demo
mark_boot_stopped
