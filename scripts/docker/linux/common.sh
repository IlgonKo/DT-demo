if [[ "$(uname -s)" != Linux ]]; then
    echo 'Run this script on the Linux Docker host.' >&2
    exit 1
fi

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd -P)"
env_file="${DT_ENV_FILE:-$project_root/.env}"
if [[ ! -f "$env_file" ]]; then
    printf 'Missing environment file %s. Copy .env.example and configure it first.\n' "$env_file" >&2
    exit 1
fi
export DT_ENV_FILE="$(cd -- "$(dirname -- "$env_file")" && pwd -P)/$(basename -- "$env_file")"
compose_dir="$project_root/docker/dt-demo"
compose=(docker compose --env-file "$DT_ENV_FILE" -f "$compose_dir/compose.yaml")
boot_service=dt-demo-boot.service
boot_stop_marker="$HOME/.local/state/dt-demo/stopped"

mark_boot_stopped() {
    mkdir -p -- "$(dirname -- "$boot_stop_marker")"
    touch -- "$boot_stop_marker"
}
