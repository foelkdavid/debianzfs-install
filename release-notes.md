## DebianZFS v1.4.0

- Hyprland uses the keyboard layout you select during installation and keeps it across desktop config updates.
- Desktop setup respects your XDG folder preferences and creates the system menu directory needed by `xdg-desktop-menu`.
- The live image and installer include additional Atheros and Broadcom Wi-Fi firmware.
- The desktop adds Sound Open Firmware for laptop audio, brightness and media key support, the OpenSSH client and FUSE 2 compatibility for AppImages.

### Download the live image

Download the ISO and matching `.iso.sha256` file. For a split image, download
every `.part.*` file, the checksum and `REASSEMBLE.txt`. Follow the instructions
to reassemble and verify the image before writing it to USB.

## NVIDIA desktop upgrade

The `nvidia` profile uses [NVIDIA’s Debian 13 repository](https://docs.nvidia.com/datacenter/tesla/driver-installation-guide/latest/debian.html)
with open kernel modules, proprietary user-space drivers, Wayland EGL, GBM,
Vulkan and NVIDIA settings. It requires a [Turing or newer GPU](https://github.com/NVIDIA/open-gpu-kernel-modules#compatible-gpus).
The change targets flickering under Hyprland. Results on physical GPUs can vary.

### Existing DebianZFS installations

If you installed the NVIDIA 550 profile on Debian 13 amd64, you can migrate
without reinstalling. Save your work, back up important data, and download
`upgrade-nvidia.py` and `upgrade-nvidia.py.sha256` from this release.
From their directory, run

```sh
sha256sum -c upgrade-nvidia.py.sha256 && sudo /usr/bin/python3 -I upgrade-nvidia.py
```

Leave the terminal open. **Reboot only after the script reports success.**
It uses the driver package's own GPU list, checks the APT plan, downloads
dependencies, snapshots the ZFS root, replaces the old graphics stack and
checks the modules and initramfs. It leaves home directories, desktop settings,
the kernel and ZFS packages alone. Future updates use APT. Add `--check`
to download and validate the plan without installing it.

The script targets the standard `zroot/ROOT/debian` layout with Secure Boot
off. It stops on unsupported hardware, existing custom driver repositories,
32-bit NVIDIA libraries or unexpected package changes. If you have a different
profile, you do not need this script.

If migration fails after the snapshot, save the error and snapshot name.
Use [ZFSBootMenu snapshot management](https://docs.zfsbootmenu.org/en/v3.0.x/online/snapshot-management.html)
to clone and boot the `before-nvidia-…` snapshot for recovery. A root snapshot
does not back up your separate home dataset.
