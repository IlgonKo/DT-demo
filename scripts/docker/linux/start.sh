#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo 'Usage: bash scripts/docker/linux/start.sh [--build]'
}

build=false
boot=false
for option in "$@"; do
    case "$option" in
        --build) build=true ;;
        --boot) boot=true ;;
        --pendant|--second-pendant) ;; # Older commands are still accepted.
        --help|-h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done

source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
if [[ "$boot" == true && -e "$boot_stop_marker" ]]; then
    exit 0
fi
if [[ "$boot" == true ]] || systemctl is-enabled --quiet "$boot_service" 2>/dev/null; then
    export DT_COMPOSE_RESTART_POLICY=on-failure
fi

# Resolve the same environment the container receives without executing the .env file.
pendant_enabled=$("${compose[@]}" config --format json | python3 -c '
import json
import sys

environment = json.load(sys.stdin)["services"]["dt-demo"].get("environment") or {}
print(environment.get("DT_PENDANT") or "")
')
if [[ "$pendant_enabled" == 1 ]]; then
    for ((attempt = 0; ; attempt++)); do
        DT_HIDRAW_MAJOR=$(awk '$2 == "hidraw" { print $1 }' /proc/devices)
        if [[ -n "$DT_HIDRAW_MAJOR" || "$boot" != true || "$attempt" -ge 19 ]]; then
            break
        fi
        sleep 1
    done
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
up=(up -d --no-build --wait --wait-timeout 30)
if [[ "$boot" != true ]]; then
    up+=(--force-recreate)
fi
if ! "${compose[@]}" "${up[@]}" dt-demo; then
    "${compose[@]}" logs --tail 50 dt-demo >&2 || true
    exit 1
fi
if [[ "$boot" != true ]]; then
    rm -f -- "$boot_stop_marker"
fi
"${compose[@]}" ps dt-demo
