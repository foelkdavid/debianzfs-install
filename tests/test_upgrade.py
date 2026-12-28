"""Host-safe checks for the self-contained NVIDIA migration release asset."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("upgrade", ROOT / "upgrade-nvidia.py")
upgrade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upgrade)


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.plan = "\n".join(f"Inst {name} (620.70.10-1 NVIDIA CUDA:developer.download.nvidia.com [amd64])"
                              for name in sorted(upgrade.REQUIRED))

    def test_release_uses_same_key_and_preferences_as_installer(self):
        scripts = ROOT / "deploy/scripts"
        self.assertEqual(upgrade.KEY, (scripts / "cuda-archive-keyring.gpg").read_bytes())
        helper = (scripts / "nvidia-repo.sh").read_text()
        self.assertEqual(upgrade.PINS.decode(), helper.split("<<'PINS'\n")[1].split("PINS\n")[0])
        self.assertIn(b"signed-by=", upgrade.SOURCE_LINE)

    def test_allow_only_driver_transition(self):
        self.assertEqual(upgrade.check_plan(self.plan + "\nRemv glx-diversions [1.2.2]", {}), "620.70.10-1")
        for extra in ("Remv steam", "Remv hyprland", "Remv libnvidia-ml1:i386",
                      "Purg glx-diversions", "Inst dkms (3.4.5-1 NVIDIA)",
                      "Inst zfs-dkms (2.4.0-1 Debian)", "Inst linux-image-amd64 (6.18 Debian)",
                      "Inst libc6 [2.4] (2.5 Debian)", "Inst nvidia-driver (550.0 Debian)"):
            with self.subTest(extra=extra), self.assertRaises(RuntimeError):
                upgrade.check_plan(self.plan + "\n" + extra, {})

    def test_missing_or_mixed_driver_is_rejected(self):
        for plan in ("", self.plan.replace("nvidia-kernel-open-dkms (620", "nvidia-kernel-open-dkms (619"),
                     self.plan.replace("developer.download.nvidia.com", "elsewhere")):
            with self.assertRaises(RuntimeError):
                upgrade.check_plan(plan, {})

    def test_hardware_specific_exclusions_win(self):
        chips = [dict(devid="0x1F02", features=["kernelopen"]),
                 dict(devid="0x1F02", subvendorid="0x1234", subdevid="0x1111", features=[]),
                 dict(devid="0x1B80", legacybranch="580", features=[])]
        self.assertTrue(upgrade.compatible(chips, (0x1F02, 0x10de, 0)))
        self.assertFalse(upgrade.compatible(chips, (0x1F02, 0x1234, 0x1111)))
        self.assertFalse(upgrade.compatible(chips, (0x1B80, 0x10de, 0)))
        self.assertFalse(upgrade.compatible(chips, (0xFFFF, 0, 0)))

    def test_reject_downgrade(self):
        with patch.object(upgrade.subprocess, "run") as run:
            run.return_value.returncode = 1
            with self.assertRaisesRegex(RuntimeError, "downgrade"):
                upgrade.check_plan(self.plan, {"nvidia-driver": "630.1"})
            self.assertEqual(run.call_args.args[0], ["dpkg", "--compare-versions", "620.70.10-1",
                                                     "ge", "630.1"])

    def test_failed_module_or_initramfs_prevents_success(self):
        def query(*args):
            if args[0] == "dpkg":
                return ""
            if args[0] == "modinfo":
                return "620.70.10"
            return "usr/lib/modules/test/kernel/another.ko"

        with patch.object(upgrade, "output", side_effect=query), patch.object(upgrade, "run"):
            with self.assertRaisesRegex(RuntimeError, "Unexpected nvidia"):
                upgrade.verify(["test"], "615.0-1")
            with self.assertRaisesRegex(RuntimeError, "ZFS missing"):
                upgrade.verify(["test"], "620.70.10-1")

    def test_unsupported_machine_is_rejected_before_staging(self):
        with tempfile.TemporaryDirectory() as work, \
                patch.object(upgrade, "preflight", side_effect=RuntimeError("unsupported")), \
                patch.object(upgrade, "staging") as stage, patch.object(upgrade, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "unsupported"):
                upgrade.migrate(Path(work), False)
            stage.assert_not_called()
            run.assert_not_called()

    def test_rerun_checks_existing_install_without_modifying_it(self):
        with patch.object(upgrade, "preflight", return_value=(
                {"nvidia-open": "620", "nvidia-driver": "620"}, ["kernel"], [])), \
                patch.object(upgrade, "verify") as verify, patch.object(upgrade, "run") as run:
            upgrade.migrate(None, False)
            verify.assert_called_once_with(["kernel"], "620")
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
