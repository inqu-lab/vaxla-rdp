import configparser
import io
import os
from pathlib import Path
import runpy
import socket
import threading
import vaxlad
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

app = runpy.run_path(str(Path(__file__).with_name("vaxla-rdp")))
state = app["settings"].__globals__


class TestRemminaProfile(unittest.TestCase):
    def test_true_color_template(self):
        config = configparser.ConfigParser(interpolation=None)
        config.read(Path(__file__).parent / "clients/vaxla-true-color.remmina", encoding="utf-8")
        profile = config["remmina"]
        self.assertEqual(profile["protocol"], "RDP")
        self.assertEqual(profile["server"], "vaxla-host.invalid")
        self.assertEqual(profile.getint("colordepth"), 24)
        self.assertEqual(profile["network"], "wan")
        self.assertEqual(profile.getint("scale"), 0)
        self.assertEqual(profile["security"], "tls")
        self.assertFalse(profile.getboolean("cert_ignore"))
        self.assertTrue(profile.getboolean("disableautoreconnect"))
        self.assertTrue(profile.getboolean("disablepasswordstoring"))
        self.assertNotIn("username", profile)
        self.assertNotIn("password", profile)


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
        self.assertIn("exec /usr/bin/vaxla-rdp local", launcher.read_text().splitlines())
        subprocess.run(["sh", "-n", launcher], check=True)

    @unittest.skipUnless(Path("/etc/X11/Xsession.d/20x11-common_process-args").is_file(),
                         "Requires Debian or Ubuntu Xsession")
    def test_xsession_accepts_packaged_command(self):
        repo = Path(__file__).resolve().parent
        for name in ("build.sh", "README.md", "vaxla-rdp", "vaxla-rdp-session", "vaxla-rdp.desktop",
                     "vaxlad.py", "vaxlad.service", "local_lock.py", "viewer.py", "desktop.py", "vaxla-disconnect.desktop"):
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

        subprocess.run([self.root / "usr/bin/vaxla-rdp", "--help"], check=True, stdout=subprocess.PIPE)
        self.assertTrue((self.root / "usr/lib/systemd/user/vaxlad.service").is_file())

    def test_migration(self):
        self.start.write_text(app["LEGACY"])
        with self.assertRaisesRegex(ValueError, "deactivate"):
            app["activate"]()
        with patch("sys.argv", ["vaxla-rdp", "deactivate"]), patch("os.getuid", return_value=1000):
            self.assertEqual(app["main"](), 0)
        app["activate"]()
        self.assertIn("exec /usr/bin/vaxla-rdp remote", self.start.read_text())

    def test_beta1_remote_launcher_still_works(self):
        self.start.write_text("#!/bin/sh\n# Växla 2.0 – xrdp-sesman\nexec /usr/bin/vaxla-rdp fjarr\n")
        self.start.chmod(0o700)
        with patch.dict(os.environ, {"DISPLAY": ":10"}, clear=True), patch("os.getuid", return_value=1000), \
                patch("subprocess.run"), patch("viewer.run", return_value=0) as attach:
            with patch("sys.argv", ["vaxla-rdp", "fjarr"]):
                self.assertEqual(app["main"](), 0)
            attach.assert_called_once_with(Path("/run/user/1000/vaxla"), "remote")
            with patch("sys.argv", ["vaxla-rdp", "deactivate"]):
                self.assertEqual(app["main"](), 0)
        self.assertFalse(self.start.exists())

    def test_english_cli_and_menu(self):
        repo = Path(__file__).resolve().parent
        help_text = subprocess.check_output([repo / "vaxla-rdp", "--help"], text=True)
        for action in app["OLD_ACTIONS"].values():
            self.assertIn(action, help_text)
        self.assertNotIn("fjarr", help_text)
        menu = configparser.ConfigParser()
        menu.read(repo / "vaxla-disconnect.desktop")
        self.assertEqual(menu["Desktop Entry"]["Exec"], "/usr/bin/vaxla-rdp disconnect")
        self.assertEqual(menu["Desktop Entry"]["Name"], "Disconnect Växla")

    def test_symlink(self):
        self.start.symlink_to(self.rdp)
        with self.assertRaises(ValueError):
            app["activate"]()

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

    def test_config(self):
        self.assertEqual(len(app["settings"]().split(":")), 32)
        with self.ses.open("a") as out:
            print("KillDisconnected=yes", file=out)
        app["settings"]()  # The Xorg viewer can end without closing Xfce.
        self.ses.write_text("[Globals]\nEnableUserWindowManager=false")
        with self.assertRaises(ValueError):
            app["settings"]()

    def test_local_does_not_read_xrdp_settings_or_password(self):
        app["activate"]()
        self.rdp.unlink()
        env = {"DISPLAY": ":0"}
        with patch.dict(os.environ, env, clear=True), patch("os.getuid", return_value=1000), \
                patch("sys.argv", ["vaxla-rdp", "local"]), patch("subprocess.run") as run, \
                patch("viewer.run", return_value=0) as attach:
            run.return_value.stdout = "yes\n"
            self.assertEqual(app["main"](), 0)
            self.assertEqual(run.call_args.args[0], ["systemctl", "--user", "start", "vaxlad.service"])
            attach.assert_called_once_with(Path("/run/user/1000/vaxla"), "local")

    def test_missing_linger_warning_cannot_time_out_into_desktop(self):
        for choice in [0, 1, 10]:
            with self.subTest(choice=choice), patch("subprocess.run") as run, \
                    patch("sys.stderr", new_callable=io.StringIO):
                run.side_effect = [subprocess.CompletedProcess([], 0, "no\n"),
                                   subprocess.CompletedProcess([], choice)]
                self.assertEqual(app["confirm_persistence"](), choice == 10)
                self.assertIn("xmessage", run.call_args.args[0])

    def test_multimon_disabled(self):
        default = self.rdp.read_text()
        for value in ("allow_multimon=false", "", "allow_multimon=true"):
            with self.subTest(value=value):
                self.rdp.write_text(default.replace("allow_multimon=true", value))
                with patch("sys.stderr", new_callable=io.StringIO) as error:
                    app["settings"]()
                self.assertEqual("allow_multimon=true" in error.getvalue(), value != "allow_multimon=true")


class TestSeat(unittest.TestCase):
    def setUp(self):
        self.seat = vaxlad.Seat(self)
        self.addCleanup(self.seat.close)
        self.display = ":2025"

    def alive(self):
        return True

    def send(self, command):
        server, client = socket.socketpair()
        self.addCleanup(client.close)
        client.settimeout(2)
        client.sendall(command.encode() + b"\n")
        self.seat.accept(server)
        return client

    def test_transfer_requires_old_viewer_to_exit(self):
        old = self.send("local")
        self.assertEqual(vaxlad.request(old), b"OK\n")
        self.assertEqual(vaxlad.request(self.send("status")), b":2025 local\n")
        result = []
        def viewer():
            with old:
                result.append(old.recv(1))
        closer = threading.Thread(target=viewer)
        closer.start()
        new = self.send("remote")
        closer.join(2)
        self.assertEqual(result, [b""])
        self.assertEqual(vaxlad.request(new), b"OK\n")
        self.assertEqual(vaxlad.request(self.send("status")), b":2025 remote\n")
        new.close()
        self.assertEqual(vaxlad.request(self.send("disconnect")), b"OK\n")
        self.assertEqual(vaxlad.request(self.send("status")), b":2025 idle\n")

    def test_hung_viewer_blocks_takeover(self):
        old = self.send("local")
        self.assertEqual(vaxlad.request(old), b"OK\n")
        release = self.seat.release
        with patch.object(self.seat, "release", side_effect=lambda: release(0.01)):
            self.assertEqual(vaxlad.request(self.send("remote")), b"BUSY\n")
        self.assertEqual(self.seat.mode, "local")
        old.close()
        self.assertEqual(vaxlad.request(self.send("remote")), b"OK\n")

    def test_unknown_command_and_other_user(self):
        self.send("other")
        with patch("vaxlad.os.getuid", return_value=os.getuid() + 1):
            self.send("local")
        self.assertIsNone(self.seat.owner)

    def test_private_runtime_dir_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            directory.chmod(0o755)
            with self.assertRaises(ValueError):
                vaxlad.serve(directory)


if __name__ == "__main__":
    unittest.main(module=None, argv=["unittest", "discover", "-s", str(Path(__file__).parent)])
