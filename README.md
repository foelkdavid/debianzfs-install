# DebianZFS

An interactive Debian 13 Trixie ZFS installer for amd64 UEFI systems, with
optional Hyprland and Noctalia desktop deployment.

Prebuilt live ISOs are published on the
[Releases](https://github.com/foelkdavid/debianzfs-install/releases) page.
For split releases, download all `.part.*` files, the `.iso.sha256` file and
`REASSEMBLE.txt`, then reassemble and verify with `sha256sum -c`.

## Build an image

Requires an amd64 Linux host, Docker, GNU Make, `flock` and internet access.

```sh
git clone --recurse-submodules https://github.com/foelkdavid/debianzfs-install.git
cd debianzfs-install
make iso                  # make does the same
make clean                # remove build files and caches; keep iso/
```

Output: `iso/debianzfs-live-amd64-YYYYMMDDTHHMMSSZ.iso` and a matching `.iso.sha256`.
Timestamps are UTC; previous images are kept.
Set `CONFIG_VERSION` in `Makefile` to a config release tag, commit or `latest`
(current `main`). Build caches persist in `.build/`.
See [build details](image/README.md).

## Use it

1. Verify the image: `cd iso && sha256sum -c *.iso.sha256`.
2. Write the ISO to a USB drive using an image writer.
3. Boot it in **x86-64 UEFI mode with Secure Boot disabled**.
4. Open **DebianZFS Install** from the launcher, or run `debianzfs-install`.
5. Configure the installation and explicitly confirm the disks to erase.
6. Reboot without the USB and log in as your configured user.

Installation requires internet access. Desktop setup is optional; when enabled,
Hyprland starts after interactive login on TTY1. Legacy BIOS installation is
not supported. Logs: `/var/log/debianzfs-install/`.

For standard Debian 13 live media, clone this repository with submodules and
run `sudo ./install.sh`. See the [installation guide](step-by-step.md).

Upgrading an existing NVIDIA 550 installation? See
[release-notes.md](release-notes.md).
