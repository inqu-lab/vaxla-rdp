import configparser
import io
import os
from pathlib import Path
import runpy
import shlex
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
        self.rdp.write_text("[Globals]\nport=3389\nallow_multimon=true\ncertificate=\n[Xorg]\ncode=20\n")
        (self.root / "cert.pem").write_text("-----BEGIN CERTIFICATE-----\nYQ==\n-----END CERTIFICATE-----\n")

    def test_xsession_launcher(self):
        # Xsession.d/20x11-common_process-args rejects multiple arguments.
        repo = Path(__file__).resolve().parent
        ini = configparser.ConfigParser()
        ini.read(repo / "vaxla-rdp.desktop")
        entry = ini["Desktop Entry"]
        self.assertEqual(entry["Exec"], "/usr/bin/vaxla-rdp-session")
        self.assertEqual(entry["TryExec"], entry["Exec"])
        launcher = repo / Path(entry["Exec"]).name
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertIn("exec /usr/bin/vaxla-rdp lokal", launcher.read_text().splitlines())
        subprocess.run(["sh", "-n", launcher], check=True)

    @unittest.skipUnless(Path("/etc/X11/Xsession.d/20x11-common_process-args").is_file(),
                         "Requires Debian or Ubuntu Xsession")
    def test_xsession_accepts_packaged_command(self):
        repo = Path(__file__).resolve().parent
        for name in ("build.sh", "README.md", "vaxla-rdp", "vaxla-rdp-session", "vaxla-rdp.desktop"):
            (self.root / name).symlink_to(repo / name)
        subprocess.run(["sh", "build.sh"], cwd=self.root, check=True, stdout=subprocess.PIPE)
        package, = (self.root / "dist").glob("*.deb")
        subprocess.run(["dpkg-deb", "-x", package, self.root], check=True)
        ini = configparser.ConfigParser()
        ini.read(self.root / "usr/share/xsessions/vaxla-rdp.desktop")
        args = shlex.split(ini["Desktop Entry"]["Exec"])
        args[0] = str(self.root / args[0].lstrip("/"))
        script = """
        message() { echo "$*" >&2; exit 1; }
        STARTUP=
        . /etc/X11/Xsession.d/20x11-common_process-args
        test "$STARTUP" = "$1"
        """
        subprocess.run(["sh", "-c", script, "Xsession", *args], check=True)

    def test_separate_desktops(self):
        for pid, name in [(101, "xfce4-session"), (102, "other"), (103, "xfce4-session")]:
            directory = self.root / str(pid)
            directory.mkdir()
            (directory / "comm").write_text(name + "\n")
        with patch.dict(os.environ, {"DISPLAY": ":0"}, clear=True), patch("sys.stdout", new_callable=io.StringIO) as out:
            app["session_report"](self.root)
        self.assertIn("101, 103", out.getvalue())
        self.assertIn("flera Xfce-sessioner", out.getvalue())
        self.assertIn("Växla RDP", out.getvalue())

    def test_xrdp_marker(self):
        for marker in ["1", "3245"]:
            with patch.dict(os.environ, {"DISPLAY": ":10.0", "XRDP_SESSION": marker}), patch("sys.stdout", new_callable=io.StringIO) as out:
                app["session_report"](self.root)
            self.assertIn("DISPLAY=:10.0  XRDP_SESSION=ja", out.getvalue())
            self.assertNotIn("saknar xRDP-markör", out.getvalue())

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
            self.assertIn("/multimon", args)
            self.assertIn("/f", args)
            self.assertNotIn("/span", args)
            self.assertIn("-auto-reconnect", args)
            self.assertIn("/sec:tls", args)
            self.assertIn("/cert:fingerprint:sha256:" + (digest.hex(":") if v == "2" else digest.hex()), args)

    def test_multimon_disabled(self):
        default = self.rdp.read_text()
        for value in ("allow_multimon=false", "", "allow_multimon=true"):
            with self.subTest(value=value):
                self.rdp.write_text(default.replace("allow_multimon=true", value))
                with patch("sys.stderr", new_callable=io.StringIO) as error:
                    port, _ = app["settings"]()
                self.assertEqual(port, 3389)
                self.assertEqual("allow_multimon=true" in error.getvalue(), value != "allow_multimon=true")


if __name__ == "__main__":
    unittest.main()
