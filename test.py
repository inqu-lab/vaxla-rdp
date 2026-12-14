import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

app = runpy.run_path(str(Path(__file__).with_name("vaxla-rdp")))
state = app["settings"].__globals__


class TestSession(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        state["CONFIG"] = self.root
        self.start = state["START"] = self.root / "startwm.sh"
        self.ses = self.root / "sesman.ini"
        self.rdp = self.root / "xrdp.ini"
        self.ses.write_text("[Globals]\nEnableUserWindowManager=true\nUserWindowManager=startwm.sh\n"
                            "[Sessions]\nKillDisconnected=false\nPolicy=Default\n")
        self.rdp.write_text("[Globals]\nport=3389\ncertificate=\n[Xorg]\ncode=20\n")
        (self.root / "cert.pem").write_text("-----BEGIN CERTIFICATE-----\nYQ==\n-----END CERTIFICATE-----\n")

    def test_existing_start(self):
        self.start.write_text("custom")
        with self.assertRaises(ValueError):
            app["activate"]()
        self.assertEqual(self.start.read_text(), "custom")

    def test_activate(self):
        app["activate"]()
        app["activate"]()
        self.assertTrue(os.access(self.start, os.X_OK))
        subprocess.run(["sh", "-n", self.start], check=True)

    def test_policy(self):
        for option in ("Policy=Separate", "Policy=UBI", "KillDisconnected=yes"):
            with self.ses.open("a") as out:
                print(option, file=out)
            with self.assertRaises(ValueError):
                app["settings"]()

    def test_rdp(self):
        port, digest = app["settings"]()
        self.assertEqual(port, 3389)
        for v in ("2", "3"):
            output = subprocess.CompletedProcess([], 0, f"This is FreeRDP version {v}.12.0", "")
            with patch("shutil.which", return_value="/usr/bin/xfreerdp"), patch("subprocess.run", return_value=output):
                args = app["command"](port, digest)
            self.assertIn("/v:127.0.0.1:3389", args)
            self.assertIn("-auto-reconnect", args)
            self.assertIn("/sec:tls", args)
            self.assertIn("/cert:fingerprint:sha256:" + (digest.hex(":") if v == "2" else digest.hex()), args)


if __name__ == "__main__":
    unittest.main()
