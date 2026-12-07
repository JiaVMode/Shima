"""Regression checks for native viewer reentry and progress-window handling."""
import unittest
from unittest.mock import patch

import shima_workflows as w


class WorkflowGuards(unittest.TestCase):
    def test_existing_viewer_is_not_sent_another_program(self):
        state = {"state": "open", "windows": [{"hwnd": 123}], "course": None}
        with patch.object(w, "get_viewer_state", return_value=state), patch.object(w, "_click_client_point") as click:
            self.assertEqual(w.open_3d_viewer()["state"], "open")
            click.assert_not_called()
            self.assertNotIn("program_transfer_requested", state)

    def test_disabled_window_is_not_focused(self):
        with patch.object(w.b, "window", return_value={"enabled": False}), patch.object(w.b, "set_foreground") as focus:
            with self.assertRaisesRegex(RuntimeError, "disabled"):
                w._restore({"hwnd": 123})
            focus.assert_not_called()

    def test_known_progress_is_running_and_unknown_dialog_needs_review(self):
        with patch.object(w, "_windows", return_value=[{"class": "TDevLoadForm"}]), patch.object(w, "_children", return_value=[]):
            self.assertEqual(w._dialog_state()["state"], "running")
        with patch.object(w, "_windows", return_value=[{"class": "UnknownVendorWarning"}]), patch.object(w, "_children", return_value=[]):
            self.assertEqual(w._dialog_state()["state"], "needs_input")


if __name__ == "__main__":
    unittest.main()
