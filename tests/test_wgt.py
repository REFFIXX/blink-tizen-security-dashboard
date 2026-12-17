"""The unsigned package Apps2Samsung re-signs."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.build_wgt import build_unsigned_wgt

ROOT = Path(__file__).resolve().parent.parent


class WgtTests(unittest.TestCase):
    def test_config_xml_is_at_the_archive_root(self) -> None:
        temp = tempfile.TemporaryDirectory()
        try:
            out = Path(temp.name) / "BlinkLive.wgt"
            build_unsigned_wgt(ROOT / "tizen", out)
            with zipfile.ZipFile(out) as archive:
                names = archive.namelist()
            self.assertIn("config.xml", names)
            self.assertIn("index.html", names)
            self.assertIn("js/app.js", names)
            self.assertIn("config.js", names)
            self.assertNotIn("author-signature.xml", names)
            self.assertFalse(any(name.startswith("/") or "\\" in name or ".." in name for name in names))
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
