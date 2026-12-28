#!/usr/bin/env bash
# Shared by the target, standalone deployment and disposable ISO builder.
set -Eeuo pipefail
case $(dpkg --print-architecture) in
    amd64) arch=x86_64 ;;
    arm64) arch=sbsa ;;
    *) echo 'Unsupported NVIDIA repository architecture.' >&2; exit 1 ;;
esac
repo=https://developer.download.nvidia.com/compute/cuda/repos/debian13/$arch
key=/usr/share/keyrings/cuda-archive-keyring.gpg
source_file=/etc/apt/sources.list.d/cuda-debian13-$arch.list
# NVIDIA's Debian 13 cuda-keyring_1.1-1_all.deb, also published as 8793F200.pub.
# Fingerprint 02182E60104FCDC26EAE1B8597A5D4CB8793F200.
if [[ ! -s $key ]]; then
    install -D -m 644 "$(dirname -- "$0")/cuda-archive-keyring.gpg" "$key"
fi
printf 'deb [signed-by=%s] %s/ /\n' "$key" "$repo" > "$source_file"
# Prefer a coherent vendor stack even during -t trixie-backports transactions.
# The bundled ISO cache has priority 1001 and retains its matching snapshot.
cat > /etc/apt/preferences.d/debianzfs-nvidia <<'PINS'
Package: *nvidia* libnv* libcuda* libxnvctrl* libnccl* cuda-*
Pin: origin developer.download.nvidia.com
Pin-Priority: 995

# Keep shared infrastructure such as DKMS on Debian for the ZFS root.
Package: *
Pin: origin developer.download.nvidia.com
Pin-Priority: 100
PINS
