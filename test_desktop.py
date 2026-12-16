import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from desktop import Desktop, _stop


class TestDesktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.desk = Desktop(self.root)
        self.server = Mock(pid=100, **{"poll.return_value": None})
        self.session = Mock(pid=200, **{"poll.return_value": None})
        self.rfb = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.rfb.close)
        self.kill = self.patch("desktop.os.killpg")
        self.auth = self.patch("desktop.subprocess.run", side_effect=self.xauth)
        self.start = self.patch("desktop.subprocess.Popen", side_effect=self.launch)

    def patch(self, name, **kwargs):
        mock = patch(name, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def xauth(self, args, **kwargs):
        self.assertEqual(args[-1], self.desk.authority)
        self.assertEqual(self.desk.authority.read_bytes(), b"")
        self.desk.authority.write_bytes(b"test")

    def launch(self, args, **kwargs):
        if args[0] == "Xtigervnc":
            self.rfb.bind(str(self.desk.socket))
            self.desk.socket.chmod(0o600)
            os.write(kwargs["pass_fds"][0], f"{args[1][1:]}\n".encode())
            return self.server
        self.assertEqual(args, ["dbus-run-session", "--", "xfce4-session"])
        return self.session

    def test_isolated_desktop(self):
        self.desk.authority.write_bytes(b"old cookie")
        self.desk.socket.touch()
        outer = dict(DISPLAY=":0", XAUTHORITY="/outer", WAYLAND_DISPLAY="wayland-0",
                     XRDP_SESSION="1", SESSION_MANAGER="old", DBUS_SESSION_BUS_ADDRESS="old")
        with patch.dict(os.environ, outer), self.desk as desk:
            self.assertTrue(desk.alive())
            command = self.start.call_args_list[0].args[0]
            for flag, value in [("-rfbport", "-1"), ("-rfbunixpath", desk.socket),
                                ("-nolisten", "tcp"), ("-auth", desk.authority)]:
                self.assertEqual(command[command.index(flag)+1], value)
            for flag in ("-NeverShared", "-DisconnectClients=0", "-AcceptCutText=0", "-SendCutText=0"):
                self.assertIn(flag, command)
            self.assertRegex(self.auth.call_args.kwargs["input"], r"^add :\d+ \. [0-9a-f]{32}\n$")
            env = self.start.call_args.kwargs["env"]
            self.assertEqual(env["XAUTHORITY"], str(desk.authority))
            self.assertEqual(env["DISPLAY"], desk.display)
            self.assertEqual(env["VAXLA_SESSION"], "1")
            for name in set(outer) - {"DISPLAY", "XAUTHORITY"}:
                self.assertNotIn(name, env)
            self.session.poll.return_value = 0  # Xfce logout.
            self.assertFalse(desk.alive())
        self.kill.assert_called_once_with(self.server.pid, signal.SIGTERM)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_xserver_exit_stops_session(self):
        with self.desk as desk:
            self.server.poll.return_value = 1
            self.assertFalse(desk.alive())
        self.kill.assert_called_once_with(self.session.pid, signal.SIGTERM)

    def test_no_cookie_no_server(self):
        self.auth.side_effect = None
        with self.assertRaises(RuntimeError), self.desk:
            self.fail()
        self.start.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_server_failed_before_ready(self):
        self.start.side_effect = None
        self.start.return_value = self.server
        with self.assertRaises(RuntimeError), self.desk:
            self.fail()
        self.start.assert_called_once()
        self.kill.assert_called_once_with(self.server.pid, signal.SIGTERM)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_unprotected_socket_refused(self):
        def insecure(args, **kwargs):
            server = self.launch(args, **kwargs)
            self.desk.socket.chmod(0o666)
            return server
        self.start.side_effect = insecure
        with self.assertRaises(RuntimeError), self.desk:
            self.fail()
        self.start.assert_called_once()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_stop_escalates_on_timeout(self):
        self.server.wait.side_effect = [subprocess.TimeoutExpired("X", 3), 0]
        _stop(self.server)
        self.kill.assert_called_with(self.server.pid, signal.SIGKILL)


if __name__ == "__main__":
    unittest.main()
