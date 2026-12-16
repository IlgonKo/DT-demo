#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 0 ]]; then
    echo 'Usage: bash scripts/docker/linux/install-boot-service.sh' >&2
    exit 2
fi
if [[ "$(uname -s)" != Linux || ! -d /run/systemd/system ]]; then
    echo 'Run this script on the Linux Docker host with systemd.' >&2
    exit 1
fi
if [[ "$(id -u)" == 0 ]]; then
    echo 'Run this script as your Docker user. It uses sudo to install the service.' >&2
    exit 1
fi
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
container=$(docker ps --all --quiet --no-trunc --filter 'name=^/dt-demo$' \
    --filter 'label=com.docker.compose.service=dt-demo')

unit_value() {
    local value=$1
    value=${value//\\/\\\\}
    value=${value//\"/\\\"}
    printf '"%s"' "${value//%/%%}"
}

definition=$(mktemp)
trap 'rm -f -- "$definition"' EXIT
cat > "$definition" <<EOF
[Unit]
Description=Start DT Demo with the host device configuration
Requires=docker.service
Wants=network-online.target
After=docker.service network-online.target

[Service]
Type=oneshot
User=$(id -un)
Environment=$(unit_value "DT_ENV_FILE=$DT_ENV_FILE")
ExecStart=:/usr/bin/bash $(unit_value "$project_root/scripts/docker/linux/start.sh") --boot
TimeoutStartSec=90

[Install]
WantedBy=multi-user.target
EOF

sudo install -m 0644 -- "$definition" "/etc/systemd/system/$boot_service"
sudo systemctl daemon-reload
if [[ -n "$container" ]]; then
    if [[ "$(docker inspect --format '{{.State.Running}}' "$container")" == false ]]; then
        mark_boot_stopped
    fi
    docker update --restart on-failure "$container" >/dev/null
fi
sudo systemctl enable "$boot_service"
