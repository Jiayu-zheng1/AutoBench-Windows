"""Windows 配置目录与旧版双平台配置兼容测试。"""

import importlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import app.utils.config as config
import app.utils.constants as constants


class WindowsConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(
            os.environ, {"APPDATA": self.tmp}
        ):
            importlib.reload(constants)
            importlib.reload(config)
        config.SYSTEM_CONFIG_PATH = os.path.join(constants.CONFIG_DIR, "system_config.json")
        config.LEGACY_CONFIG_DIR = os.path.join(self.tmp, "missing")
        config._legacy_migrated = False

    def tearDown(self):
        importlib.reload(constants)
        importlib.reload(config)

    def test_config_dir_under_appdata(self):
        self.assertEqual(constants.CONFIG_DIR, os.path.join(self.tmp, "AutoBench"))

    def test_load_creates_dir_and_roundtrip(self):
        config.save_config({**config.DEFAULTS, "dut_location_id": "1-3.4"})
        self.assertTrue(os.path.isdir(constants.CONFIG_DIR))
        self.assertEqual(config.load_config()["dut_location_id"], "1-3.4")
        with open(config.SYSTEM_CONFIG_PATH, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["dut_location_id"], "1-3.4")

    def test_legacy_profiles_flattened(self):
        os.makedirs(constants.CONFIG_DIR, exist_ok=True)
        with open(config.SYSTEM_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "platform_mode": "macos",
                    "profiles": {
                        "windows": {"channel_count": 6},
                        "macos": {"channel_count": 2},
                    },
                },
                f,
            )
        self.assertEqual(config.load_config()["channel_count"], 6)


if __name__ == "__main__":
    unittest.main()
