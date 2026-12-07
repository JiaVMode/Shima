"""Verify that separate controller processes cannot own the GUI mutex together."""
from pathlib import Path
import subprocess
import sys
import unittest
from shima_lock import gui_lock


@unittest.skipUnless(sys.platform == "win32", "Windows kernel mutex")
class LockTests(unittest.TestCase):
    def test_cross_process_exclusion_and_release(self):
        script = "from shima_lock import gui_lock\nwith gui_lock('holder'):\n print('READY', flush=True)\n input()\n"
        child = subprocess.Popen([sys.executable, "-c", script], cwd=Path(__file__).parent,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), "READY")
            with self.assertRaisesRegex(RuntimeError, "Another controller"):
                with gui_lock("contender", timeout_seconds=0.05):
                    self.fail("The second process acquired an owned mutex")
        finally:
            child.communicate("\n", timeout=5)
        self.assertEqual(child.returncode, 0)
        with gui_lock("after holder exits", timeout_seconds=0.2):
            pass

    def test_exception_releases_ownership(self):
        with self.assertRaises(ValueError):
            with gui_lock("exception"):
                raise ValueError("test exception")
        with gui_lock("subsequent acquisition", timeout_seconds=0):
            pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
