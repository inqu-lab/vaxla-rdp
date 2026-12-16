import os
from pathlib import Path
import select
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import local_lock


class LocalLockTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.settings = Path(tmp.name) / "vaxla" / "idle-seconds"
        self.settings.parent.mkdir()
        config = patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp.name})
        config.start()
        self.addCleanup(config.stop)

    def test_timer(self):
        self.assertEqual(local_lock.idle_seconds(), 300)
        self.settings.write_text("120\n")
        self.assertEqual(local_lock.idle_seconds(), 120)
        for setting in ["0", "-1", "32768", "abc", ""]:
            with self.subTest(setting=setting):
                self.settings.write_text(setting)
                with self.assertRaises(ValueError):
                    local_lock.idle_seconds()

    @patch("local_lock.subprocess.run")
    def test_uses_physical_display_and_logind_session(self, run):
        env = {"DISPLAY": ":0", "XDG_SESSION_ID": "c1", "HOME": "/temporary"}
        args = local_lock.watch(env)
        self.assertEqual(run.call_args_list[0].args[0], ["xset", "s", "300", "0"])
        self.assertEqual(run.call_args_list[0].kwargs["env"], env)
        self.assertEqual(args[:5], ["xss-lock", "--transfer-sleep-lock", "--session", "c1", "--"])
        self.assertNotIn("--session", local_lock.watch({"DISPLAY": ":1"}))

    def test_sleep_delay_held_until_read_end_closes(self):
        read, write = os.pipe()
        with os.fdopen(read, "rb") as inhibitor:
            with subprocess.Popen(["/usr/bin/python3", "-I", local_lock.__file__],
                                  stdout=subprocess.PIPE, pass_fds=(write,),
                                  env={"XSS_SLEEP_LOCK_FD": str(write)}) as helper:
                os.close(write)
                self.assertTrue(select.select([helper.stdout], [], [], 3)[0])
                self.assertEqual(helper.stdout.read(1), b"L")
                self.assertFalse(select.select([inhibitor], [], [], 0.1)[0])
                helper.stdout.close()
                self.assertTrue(select.select([inhibitor], [], [], 2)[0])
                self.assertEqual(inhibitor.read(), b"")
                self.assertEqual(helper.wait(timeout=2), 0)
