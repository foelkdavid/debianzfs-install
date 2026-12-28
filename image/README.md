# Debian ZFS live image

`build.sh` builds the amd64 Debian 13 Trixie UEFI live ISO. The live desktop is
configured by `deploy/deploy.sh`, package arrays in `deploy/vars.sh`, and the
selected [DebianZFS configuration](https://github.com/foelkdavid/debianzfs-config).
Live and installed users receive the same config commit. The builder checks
that the selected Hyprland configuration includes Thunar.
The live session uses the Intel
profile for its generic Mesa desktop; the ISO's local APT repository includes
all five installer GPU profiles, including both VM guest integrations.
The builder uses NVIDIA’s signed Debian 13 repository to cache the driver.
Only targets selecting `nvidia` enable that repository for updates.
The live user's Noctalia session uses the bundled plugin-free Gruvbox settings
and Debian wallpaper at `/opt/media/wall/debianzfs_1.png`.
NetworkManager starts with wired DHCP, and `wpa_supplicant` provides Wi-Fi
configuration through Noctalia's network panel. The image restores
`/etc/resolv.conf` at boot as a link to NetworkManager's runtime resolver file.
Noctalia auto-lock is disabled for the autologin live user. **DebianZFS Help**
opens the documentation site, and **DebianZFS Ticket** opens the pre-labeled
GitHub issue form; both have bundled icons and are also installed in the
system built by the installer. A live-only **DebianZFS Install** application
launcher opens the installer in Alacritty and leaves the terminal open when it
exits. It is available from the Hyprland app launcher and is not placed in a
desktop folder.

The ISO's GRUB and Syslinux menus use the selected config release's
`wallpapers/debianzfs_1.png`. `prepare-boot-menu.py` uses Pillow in the build
container to generate fitted, dimmed 800×600 GRUB and 640×480 Syslinux
backgrounds; readable menu templates are under `image/boot-menu/`. Ordinary
live-build menu entries, firmware settings, and recovery options are retained.

The live system uses Debian's stock Plymouth `spinner` theme with `quiet splash`.
The image hook selects the theme and rebuilds its initramfs. The same theme is
installed for clean and desktop target installations, before their final
initramfs rebuild. It does not use the wallpaper. Press Escape for boot output.
Installed systems retain the existing ZFSBootMenu selection and encryption
unlock screens before Plymouth starts; no ZFSBootMenu EFI image is customized.
Graphical output depends on the firmware/framebuffer and GPU driver. Preparing
these files does not update an existing ISO; rebuild the image to include them.

Intel Wi-Fi, Realtek and MediaTek firmware are included in the live image
and installed by default in both clean and desktop targets. Noctalia's bar
shows the battery widget between brightness and the session menu in live
and installed desktops (battery information requires supported hardware).

When installing with a custom Debian mirror, the installer downloads a fresh
bootstrap from that mirror. The bundled bootstrap archive is only used with
its matching `https://deb.debian.org/debian` mirror; its APT indexes cannot be
reused with a different mirror hostname or path.

The image also contains the installer and a tarball for debootstrap's Debian
base packages. During installation, the ISO is mounted read-only into the
target chroot and APT pins its matching package repository, so base, kernel,
ZFS and desktop packages use the bundled archives. A standard Debian live
image without this cache follows the existing mirror-based installation path.

## Build and verify

Use an amd64 Linux host with Git, GNU Make, `flock`, Docker and internet
access. From the repository root, run `make` or `make iso`. This starts a
privileged Debian Trixie container with host networking, read-only source,
and writable mounts for `.build/` and `iso/`. Only build trusted sources.

The Makefile pins `CONFIG_VERSION` to config commit `96e00f7`. Override it for one build with
`make iso CONFIG_VERSION=<tag-or-commit>` or use `CONFIG_VERSION=latest` to
fetch the current `main`. Package versions still depend on the Debian,
backports and Noctalia repositories at build time.

The builder reuses package downloads, bootstrap files and the config checkout
in `.build/`. It recreates the desktop root on each build. Use `make clean` for
a fresh cache. A shared lock prevents simultaneous builds and cleanup.

Each successful build adds `iso/debianzfs-live-amd64-YYYYMMDDTHHMMSSZ.iso`
(UTC) and its matching `.iso.sha256` file. Verify them with
`(cd iso && sha256sum -c ./*.iso.sha256)`. Earlier builds survive cleanup.

Pushing a `v*` tag runs the same build and verifies the checksum. For images
of at least 1,900 MiB, CI splits the release copy into 1,800 MiB parts and
compares the reassembled bytes with the original. The release includes
`REASSEMBLE.txt` for split images. The Actions artifact retains the full ISO.

The build and tests do not establish support for every physical GPU. Secure Boot
must be disabled, matching the installer requirements.
