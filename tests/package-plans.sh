#!/usr/bin/env bash
# Real APT simulations in a fresh disposable Trixie container, no desktop install.
set -Eeuo pipefail
[[ -f /.dockerenv && $EUID == 0 ]] || { echo 'Disposable root Docker container required.' >&2; exit 1; }
REPO=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
apt-get update
apt-get install -y --no-install-recommends curl ca-certificates python3
python3 "$REPO/deploy/scripts/debian-sources.py" /etc/apt --write
curl -fL https://pkg.noctalia.dev/deb/nickh-archive-keyring.deb -o /tmp/noctalia-keyring.deb
dpkg -i /tmp/noctalia-keyring.deb
curl -fL https://pkg.noctalia.dev/deb/noctalia-trixie.sources -o /etc/apt/sources.list.d/noctalia-trixie.sources
apt-get update
for profile in intel amd nouveau vm nvidia; do
    if [[ $profile == nvidia ]]; then
        bash "$REPO/deploy/scripts/nvidia-repo.sh"
        apt-get update
    fi
    plan=$(GPU_DRIVER=$profile VM_GUEST=qemu bash "$REPO/deploy/deploy.sh" --dry-run)
    read -r -a normal <<< "$(sed -n 's/^Packages: //p' <<< "$plan")"
    read -r -a backports <<< "$(sed -n 's/^Backports: //p' <<< "$plan")"
    read -r -a noctalia <<< "$(sed -n 's/^Noctalia: //p' <<< "$plan")"
    # Resolve normal candidates in one call to avoid repeatedly loading the indexes.
    declare -A candidates=()
    while read -r package version; do candidates[$package]=$version; done < <(
        LC_ALL=C apt-cache policy "${normal[@]}" "${noctalia[@]}" |
            awk '/^[^ ]+:/ {name=$1; sub(/:$/, "", name)} $1 == "Candidate:" {print name, $2}'
    )
    requests=()
    for package in "${normal[@]}" "${noctalia[@]}"; do
        case $package in
            libgl1-mesa-dri|libegl-mesa0|mesa-*|nvidia-*|libnvidia-*|libgles-nvidia*|pipewire-*|wireplumber|libspa-0.2-bluetooth|curl|libcurl4t64)
                requests+=("$package") ;;
            *)
                candidate=${candidates[$package]:-}
                [[ -n $candidate && $candidate != '(none)' ]]
                requests+=("$package=$candidate") ;;
        esac
    done
    for package in "${backports[@]}"; do requests+=("$package/trixie-backports"); done
    apt-get --simulate -t trixie-backports install --no-install-recommends "${requests[@]}" > "/tmp/plan-$profile.log"
    if [[ $profile == nvidia ]]; then
        mapfile -t cache < <(bash "$REPO/image/package-manifest.sh" cache nvidia)
        apt-get --simulate --reinstall -t trixie-backports install "${cache[@]}" \
            "${backports[@]/%//trixie-backports}" > /tmp/plan-nvidia-cache.log
        for plan_file in /tmp/plan-nvidia{,-cache}.log; do
            grep -E '^Inst dkms .*Debian:' "$plan_file"
            grep -E '^Inst nvidia-vaapi-driver .*Debian' "$plan_file"
            for package in nvidia-driver nvidia-kernel-open-dkms nvidia-driver-cuda nvidia-settings \
                nvidia-persistenced libnvidia-allocator1 libnvidia-egl-gbm1 libnvidia-egl-wayland21 \
                libgles-nvidia1 libgles-nvidia2 libnvidia-encode1 nvidia-vulkan-icd; do
                grep -E "^Inst $package .*developer[.]download[.]nvidia[.]com" "$plan_file"
            done
        done
    fi
    echo "PASS: actual APT transaction simulation ($profile)"
done
