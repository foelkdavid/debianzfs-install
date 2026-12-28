#!/usr/bin/python3 -I
"""Migrate a DebianZFS Trixie NVIDIA desktop to the official open-module stack."""
import argparse
import base64
import datetime
import fcntl
import gzip
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

# Embedded for the standalone release. Tests compare these with the installer.
# NVIDIA Debian 13 key 02182E60104FCDC26EAE1B8597A5D4CB8793F200
KEY = base64.b64decode("""
mQINBGifVE8BEAC93Cb4eItzcGtiuMHka7LfZiUJctF6LiwOG/gGbZeHzN8/pGg/62Ttxy0xEWl7
AChtmQfH5b1+SvlMs0ZciN0E2LURantgw8sH+4v8f1cEa0/zEGerzmNFlpdjPShvkPhD3bVchreN
+D0mK/jhhk8DjJtgZTn2DsAaKq73hVLldM2YSFO3n/5zgeqhTnUY0C1z+2ovMr5FCtRSRFzxl6Qx
3XezWjMzqwJx+xhpZ0cqXMgMt0Pof3VH7FuQyWu97HbhaZJVVBzlqyg30xrMpeDv3R4bjwY0whac
bP/ZNxCXtkqgItQ02L7to+3doNdIZPJ8rReM5UAQfa3rEjUPEdBn3QnkvGFOvv0IXXDqtp5jQhYC
6dEAnxj1Qkcb5bCK1G9g6OB5Evc1ts9uW1+jr8JP8l/YYNepBCbIXauuYTj2f98dO2FykLfuGQ7E
Lne4vCpI2+5Vp4JqnynJPA0KevA7jc3HWE0shPMgEa/Cxi2O2bNf0qdhQYTlXFJJVYigd4aTnDlF
T4pmrIyX5rseTKCADkqgOagZbOJXLt2K2m0sQVNTVwfPpjEYvJroFTFPPzYk3n4dIJfItS5H5DE8
TLa1x4fwZFlM9XaPHbJg5GLN0VyBWrtccXdG9/B/iIoEUjNuEIEnT+E9z6s1Bqfj3NzCMJXO1v/L
Wm9TntrRzgKFrQARAQABtDFLaXRtYWtlciAoRGViaWFuIDEzIFRyaXhpZSkgPGtpdG1ha2VyQG52
aWRpYS5jb20+iQJFBBMBCAAvFiEEAhguYBBPzcJurhuFl6XUy4eT8gAFAmifVE8CGy8CCwkCFQoC
FgICHgUCF4AACgkQl6XUy4eT8gBf+A/9EoZKaWNS0mbO5iV1XFnhqGqS0RbHu2VXGF5lNHzPy2uk
mivaOYhnCg3WCXzUPvhNsAkyVB2WXawMvbGlU1qk+vUSF+mXKC+trh8eR9H6nCzsfLRo3+I7n5iM
OiYxNv94jHS+hZqtOA8iKDLkUfCyHnRcSCpuaEzhT1hOysp/XTMzCCEvoEyIqJxcjCtCck59NIpd
4ulXYMTse5SM+LPPujtzNJp99ujcVpHS4Tmk+RXHKpAk4yQtHNeY6TesezHZ+3TmYcGSxgGrkM9R
jmZShLOxARNmq+X1Z+lgCe/Mj9KgMaUfmHSL/vn69bV6Q1dmYV5z+Gr9Ib7KLXFmlhxucL0hUb9F
4hH7QC1EJY9zoGY/RRZ840/ZnQaAiF73Sr332h8vsQIm2I8KmHZ+1u06e9v28yOKdvcwZYoEmvti
c23SMVcntCZCKqLqlR1ory87bpxpXKSmaGgQIAP+jsv0kT+HRJHQ/nOJLwFZAqfJKWnY9REdO7Cy
/7UOefnTbNV7yzEEp+AZq7CnEY7u6EzIIbjxt6g5QjV1wcCOBVXkgWaY2KmxiZyJVDtf+alqO78P
DXdMnDRdK0pqFPrx0bLGNL4Yn9Hc/SvufXeI/tJr9RNMrjBvG0C1VVZh7ZIiMsXkd07setQEG1Y6
5/GEEDJlrSUZqQZRQjv1MaBElWAR6xQ=
""")
PINS = b"""Package: *nvidia* libnv* libcuda* libxnvctrl* libnccl* cuda-*
Pin: origin developer.download.nvidia.com
Pin-Priority: 995

# Keep shared infrastructure such as DKMS on Debian for the ZFS root.
Package: *
Pin: origin developer.download.nvidia.com
Pin-Priority: 100
"""
REPO = "https://developer.download.nvidia.com/compute/cuda/repos/debian13/x86_64/"
KEYFILE = Path("/usr/share/keyrings/cuda-archive-keyring.gpg")
SOURCE = Path("/etc/apt/sources.list.d/cuda-debian13-x86_64.list")
PREF = Path("/etc/apt/preferences.d/debianzfs-nvidia")
SOURCE_LINE = f"deb [signed-by={KEYFILE}] {REPO} /\n".encode()
ROOT = "zroot/ROOT/debian"
# These are the only old packages APT may retire. Keep the vendor's new
# GLVND libraries out of Debian's legacy GLX alternative/diversion scheme.
RETIRE = set("""
nvidia-driver-bin nvidia-egl-common libgl1-nvidia-glvnd-glx nvidia-kernel-dkms
nvidia-legacy-check nvidia-installer-cleanup nvidia-kernel-common nvidia-support
glx-alternative-nvidia glx-alternative-mesa glx-diversions nvidia-alternative
libnvidia-egl-wayland1 nvidia-smi nvidia-suspend-common
""".split())
REPLACE = {"glx-alternative-nvidia", "glx-alternative-mesa", "glx-diversions",
           "nvidia-kernel-dkms", "libnvidia-egl-wayland1"}
REQUIRED = {"nvidia-open", "nvidia-driver", "nvidia-kernel-open-dkms", "nvidia-driver-cuda",
            "libnvidia-egl-gbm1", "libnvidia-egl-wayland21", "libnvidia-allocator1",
            "libgles-nvidia2", "nvidia-vulkan-icd", "nvidia-settings"}
DRIVER = re.compile(r"(?:nvidia-.*|libnvidia-.*|lib(?:egl|glx|gles)-nvidia\d+|libcuda\d+|"
                    r"libcudadebugger\d+|libnvcuvid\d+|libnvoptix\d+|libxnvctrl\d+|"
                    r"firmware-nvidia-gsp|xserver-xorg-video-nvidia)")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def run(*args):
    subprocess.run(args, check=True)


def devices():
    result = []
    for path in Path("/sys/bus/pci/devices").iterdir():
        def number(name):
            return int((path / name).read_text(), 16)
        if number("vendor") == 0x10de and number("class") >> 16 == 3:
            result.append((number("device"), number("subsystem_vendor"), number("subsystem_device")))
    require(result, "No NVIDIA display controller detected.")
    return result


def compatible(chips, device):
    dev, vendor, sub = device
    matches = [c for c in chips if int(c["devid"], 16) == dev and
               int(c.get("subvendorid", hex(vendor)), 16) == vendor and
               int(c.get("subdevid", hex(sub)), 16) == sub]
    specific = [c for c in matches if "subdevid" in c or "subvendorid" in c]
    return any("kernelopen" in c.get("features", []) and "legacybranch" not in c
               for c in specific or matches)


def check_gpus(archive, hardware, work):
    # Read the signed repository candidate's own PCI support table before install.
    run("dpkg-deb", "-x", archive, work / "driver")
    manifest = work / "driver/usr/share/doc/nvidia-driver/supported-gpus.json.gz"
    with gzip.open(manifest, "rt") as file:
        chips = json.load(file)["chips"]
    for device in hardware:
        require(compatible(chips, device),
                f"GPU 10de:{device[0]:04x} is not listed for this driver's open modules.")


def installed():
    rows = output("dpkg-query", "-W", "-f=${Package} ${Architecture} ${db:Status-Status} ${Version}\\n")
    packages = {}
    for row in rows.splitlines():
        name, arch, status, version = row.split()
        if status != "installed":
            continue
        if arch not in ("amd64", "all"):
            require(not DRIVER.fullmatch(name) and name not in RETIRE,
                    f"Multiarch NVIDIA package {name}:{arch} needs manual migration.")
        else:
            packages[name] = version
    return packages


def check_plan(plan, packages):
    changes = {}
    for line in plan.splitlines():
        fields = line.split()
        if not fields or fields[0] not in ("Remv", "Purg", "Inst"):
            continue
        action, name = fields[:2]
        name = name.removesuffix(":amd64")
        if action != "Inst":
            require(action == "Remv" and name in RETIRE, f"Unexpected removal: {line}")
            continue
        if name in packages or fields[2].startswith("["):
            require(DRIVER.fullmatch(name), f"Unrelated upgrade: {line}")
        require(not name.startswith(("linux-", "zfs", "libzfs", "dkms", "systemd", "grub")),
                f"Unexpected system package: {line}")
        version = line.split("(", 1)[1].split()[0]
        if DRIVER.fullmatch(name):
            require("developer.download.nvidia.com" in line, f"Unexpected driver source: {line}")
        changes[name] = version
    missing = REQUIRED - changes.keys() - packages.keys()
    require(not missing, f"Incomplete driver plan: {sorted(missing)}")
    for package in changes.keys() & packages.keys():
        if changes[package] != packages[package]:
            require(subprocess.run(["dpkg", "--compare-versions", changes[package], "ge",
                                    packages[package]]).returncode == 0,
                    f"Refusing a downgrade of {package}.")
    version = changes.get("nvidia-driver")
    require(version and changes.get("nvidia-kernel-open-dkms") == version,
            "Expected a matching new NVIDIA driver and kernel module.")
    return version


def kernels():
    versions = [f.name.removeprefix("vmlinuz-") for f in Path("/boot").glob("vmlinuz-*")]
    require(platform.release() in versions, "Running kernel is missing from /boot. Reboot first.")
    for version in versions:
        require(Path(f"/lib/modules/{version}/build/Makefile").is_file(),
                f"Missing linux-headers-{version}. Install matching headers first.")
        output("modinfo", "-k", version, "-F", "version", "zfs")
    return versions


def verify(versions, version):
    require(not output("dpkg", "--audit"), "dpkg reports unfinished package configuration.")
    run("apt-get", "check")
    for kernel in versions:
        for module in ("nvidia", "nvidia_drm", "nvidia_modeset", "nvidia_uvm"):
            actual = output("modinfo", "-k", kernel, "-F", "version", module)
            require(actual == version.split("-")[0], f"Unexpected {module} {actual} for {kernel}")
        image = output("lsinitramfs", f"/boot/initrd.img-{kernel}")
        require(re.search(r"/zfs\.ko(?:\..*)?$", image, re.M), f"ZFS missing from initramfs for {kernel}")
    require(shutil.which("nvidia-smi"), "Missing nvidia-smi.")
    require(Path("/etc/modprobe.d/nvidia.conf").is_file(), "Missing NVIDIA module configuration.")
    for name in ("libEGL.so.1", "libEGL_nvidia.so.0", "libGLX_nvidia.so.0", "libGL.so.1"):
        require((Path("/usr/lib/x86_64-linux-gnu") / name).is_file(), f"Broken graphics link: {name}")
    require(Path("/usr/share/glvnd/egl_vendor.d/10_nvidia.json").is_file(),
            "Missing NVIDIA EGL vendor registration.")


def preflight():
    osinfo = platform.freedesktop_os_release()
    require(osinfo["ID"] == "debian" and osinfo.get("VERSION_CODENAME") == "trixie"
            and output("dpkg", "--print-architecture") == "amd64", "Requires Debian 13 amd64.")
    for path in ("/", "/boot", "/etc", "/usr", "/var/lib/dpkg"):
        require(output("findmnt", "-nro", "SOURCE", "-T", path) == ROOT,
                f"Expected the standard DebianZFS root layout at {path}.")
    require(output("zpool", "list", "-Ho", "health", "zroot") == "ONLINE", "Check zpool status first.")
    for var in Path("/sys/firmware/efi/efivars").glob("SecureBoot-*"):
        require(var.read_bytes()[4:] == bytes(1), "Secure Boot requires manual module signing.")
    require(not output("dpkg", "--audit"), "Repair unfinished package operations first.")
    require(not any(DRIVER.fullmatch(p) or p in RETIRE for p in output("apt-mark", "showhold").split()),
            "An NVIDIA package is held. Review apt-mark showhold before migrating.")
    require(not Path("/usr/bin/nvidia-uninstall").exists(), "Detected a manual NVIDIA installation.")
    packages = installed()
    require("nvidia-driver" in packages and "zfs-dkms" in packages, "Requires an existing NVIDIA/ZFS install.")
    return packages, kernels(), devices()


def staging(work):
    # Use private lists, preferences and downloads. A failed check must not
    # leave a new repository enabled for unattended upgrades.
    work.chmod(0o755)
    sources, prefs = work / "sources", work / "prefs"
    sources.mkdir()
    prefs.mkdir()
    for path in SOURCE.parent.iterdir():
        if path.suffix in (".list", ".sources"):
            (sources / path.name).symlink_to(path)
    for path in PREF.parent.iterdir():
        if path.is_file():
            (prefs / path.name).symlink_to(path)
    key = work / "nvidia.gpg"
    key.write_bytes(KEY)
    (sources / SOURCE.name).write_bytes(SOURCE_LINE.replace(bytes(KEYFILE), bytes(key)))
    (prefs / PREF.name).write_bytes(PINS)
    for directory in ("lists", "archives"):
        (work / directory / "partial").mkdir(parents=True)
    return ["apt-get", "-o", f"Dir::Etc::sourceparts={sources}",
            "-o", f"Dir::Etc::preferencesparts={prefs}",
            "-o", f"Dir::State::lists={work}/lists",
            "-o", f"Dir::Cache::archives={work}/archives",
            "-o", "Acquire::Retries=3", "-o", "APT::Update::Error-Mode=any",
            "-o", "Dpkg::Options::=--force-confold", "--no-install-recommends"]


def migrate(work, check_only):
    packages, versions, hardware = preflight()
    if "nvidia-open" in packages:
        verify(versions, packages["nvidia-driver"])
        print("NVIDIA open modules are already installed. No changes made.")
        return
    require(packages["nvidia-driver"].startswith("550.") and "nvidia-kernel-dkms" in packages,
            "Expected the DebianZFS 550 driver with proprietary DKMS modules.")
    for path in (SOURCE, PREF):
        require(not os.path.lexists(path), f"Existing NVIDIA configuration needs review: {path}")
    if os.path.lexists(KEYFILE):
        require(KEYFILE.is_file() and KEYFILE.read_bytes() == KEY, f"Unexpected key at {KEYFILE}")
    for path in [Path("/etc/apt/sources.list"), *SOURCE.parent.iterdir()]:
        if path.is_file() and path.suffix in (".list", ".sources"):
            require("developer.download.nvidia.com" not in path.read_text(),
                    f"Existing NVIDIA repository in {path}. No changes made.")
    config = Path("/etc/modprobe.d/nvidia.conf")
    if os.path.lexists(config):
        require(config.is_symlink() and str(config.readlink()) == "/etc/alternatives/glx--nvidia-modprobe.conf",
                f"Custom {config} needs review.")
    for path, gib in (("/", 6), (work, 2)):
        require(shutil.disk_usage(path).free >= gib * 2**30, f"Need {gib} GiB free on {path}.")
    apt = staging(work)
    run(*apt, "update")
    requests = ["nvidia-open", *(name + "-" for name in sorted(REPLACE & packages.keys()))]
    plan = output(*apt, "-s", "install", *requests)
    version = check_plan(plan, packages)
    print("Selected driver", version)
    print("Replacing", ", ".join(line.split()[1] for line in plan.splitlines() if line.startswith("Remv ")))
    run(*apt, "-y", "--download-only", "install", *requests)
    check_gpus(next((work / "archives").glob("nvidia-driver_*_amd64.deb")), hardware, work)
    require(plan == output(*apt, "-s", "install", *requests), "APT plan changed. Retry after updates finish.")
    if check_only:
        print("Compatibility and package checks passed. No driver or repository changes made.")
        return

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snapshot = f"{ROOT}@before-nvidia-{stamp}"
    run("zfs", "snapshot", snapshot)
    print("Recovery snapshot", snapshot, flush=True)
    created = []
    started = False
    try:
        for path, data in ((KEYFILE, KEY), (PREF, PINS), (SOURCE, SOURCE_LINE)):
            if path == KEYFILE and path.exists():
                require(path.read_bytes() == data, "Signing key changed.")
                continue
            with path.open("xb") as file:
                created.append(path)
                file.write(data)
        # Keep the isolated source paths valid for this transaction.
        started = True
        run(*apt, "-y", "--no-download", "install", *requests)
        run("update-initramfs", "-u", "-k", "all")
        verify(versions, version)
    except BaseException:
        if not started:
            for path in reversed(created):
                path.unlink()
        print(f"Upgrade incomplete. Do not boot the changed system. Recovery snapshot: {snapshot}",
              file=sys.stderr)
        raise
    print(f"NVIDIA {version} installed. Reboot to load the new driver.")
    print("Keep the recovery snapshot until you have verified the desktop.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="download and validate only")
    args = parser.parse_args()
    if os.geteuid():
        os.execv("/usr/bin/sudo", ["sudo", "/usr/bin/python3", "-I", str(Path(__file__).resolve()), *sys.argv[1:]])
    os.environ.update(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LC_ALL="C", DEBIAN_FRONTEND="noninteractive",
                      NEEDRESTART_MODE="l")
    os.umask(0o022)
    with open("/run/debianzfs-nvidia.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with tempfile.TemporaryDirectory(prefix="debianzfs-nvidia-", dir="/var/tmp") as tmp:
            migrate(Path(tmp), args.check)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.CalledProcessError, ValueError, StopIteration) as error:
        sys.exit(f"Upgrade stopped: {error}")
