#!/usr/bin/env python3
"""Verify packages select Colima without Apple container."""

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ROOT / ".chezmoidata/packages.yaml"


class ColimaPackagePolicyTest(unittest.TestCase):
    def test_managed_packages_select_colima_without_apple_container(self):
        packages = yaml.safe_load(PACKAGES.read_text())["packages"]["brews"]
        names = {package["name"] for package in packages}
        self.assertTrue({"colima", "docker", "docker-compose"} <= names)
        self.assertNotIn("container", names)


if __name__ == "__main__":
    unittest.main()
