#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo 'Usage: bash scripts/docker/linux/start.sh [--build]'
}

build=false
for option in "$@"; do
    case "$option" in
        --build) build=true ;;
        --pendant|--second-pendant) ;; # Older commands are still accepted.
        --help|-h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done

source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
# Resolve the same environment the container receives without executing the .env file.
pendant_enabled=$("${compose[@]}" config --format json | python3 -c '
import json
import sys

environment = json.load(sys.stdin)["services"]["dt-demo"].get("environment") or {}
print(environment.get("DT_PENDANT") or "")
')
if [[ "$pendant_enabled" == 1 ]]; then
    DT_HIDRAW_MAJOR=$(awk '$2 == "hidraw" { print $1 }' /proc/devices)
    if [[ -z "$DT_HIDRAW_MAJOR" ]]; then
        echo 'Linux hidraw is unavailable. Load the host HID driver with sudo modprobe hid.' >&2
        exit 1
    fi
    export DT_HIDRAW_MAJOR
    compose+=(-f "$compose_dir/compose.pendant.yaml")
fi

"${compose[@]}" config --quiet
if [[ "$build" == true ]]; then
    "${compose[@]}" build dt-demo
fi
if ! "${compose[@]}" up -d --no-build --force-recreate --wait --wait-timeout 30 dt-demo; then
    "${compose[@]}" logs --tail 50 dt-demo >&2 || true
    exit 1
fi
"${compose[@]}" ps dt-demo
