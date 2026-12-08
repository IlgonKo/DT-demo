#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo 'Usage: bash scripts/docker/linux/start.sh [--build] [--pendant | --second-pendant]'
}

build=false
pendant=false
second_pendant=false
for option in "$@"; do
    case "$option" in
        --build) build=true ;;
        --pendant) pendant=true ;;
        --second-pendant) pendant=true; second_pendant=true ;;
        --help|-h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done

source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
if [[ "$pendant" == true ]]; then
    compose+=(-f "$compose_dir/compose.pendant.yaml")
fi
if [[ "$second_pendant" == true ]]; then
    compose+=(-f "$compose_dir/compose.pendant-2.yaml")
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
