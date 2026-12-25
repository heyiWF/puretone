"""Offline checks for the diagnostics. No renderer or media account is needed."""
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import Mock, patch

import soap_cast_test as cast
import renderer_probe
from tcp_log_proxy import pipe


class PhaseZeroTest(unittest.TestCase):
    def test_renderer_must_be_chosen_explicitly(self):
        with patch.object(renderer_probe, "BASE", ""), self.assertRaises(SystemExit):
            renderer_probe.soap("AVTransport", "Play")

    def test_proxy_logs_only_byte_count(self):
        src, dst, output = Mock(), Mock(), StringIO()
        payload = b"<CurrentURI>PRIVATE</CurrentURI>"
        src.recv.side_effect = (payload, b"")
        with redirect_stdout(output):
            pipe(src, dst, "C->S")
        dst.sendall.assert_called_once_with(payload)
        self.assertEqual(output.getvalue().strip(), f"C->S {len(payload)} bytes")

    def exercise(self, reply):
        output = StringIO()
        with patch.object(cast, "soap", side_effect=reply), patch.object(cast.time, "sleep"), redirect_stdout(output):
            try:
                cast.run("https://cdn.example/test.mp3?value=PRIVATE", "Title")
            finally:
                self.assertNotIn("PRIVATE", output.getvalue())

    def test_fault_does_not_start_an_old_track(self):
        actions = []

        def reply(service, action, body):
            actions.append(action)
            return 200, "<s:Fault/>"

        with self.assertRaises(RuntimeError):
            self.exercise(reply)
        self.assertEqual(["SetAVTransportURI"], actions)

    def test_unavailable_volume_is_left_untouched(self):
        actions = []

        def reply(service, action, body=""):
            actions.append(action)
            return (500, "") if action == "GetVolume" else (200, "")

        self.exercise(reply)
        self.assertEqual("Stop", actions[-1])
        self.assertNotIn("SetVolume", actions)

    def test_failed_stop_still_restores_the_original_volume(self):
        actions = []

        def reply(service, action, body=""):
            actions.append((action, body))
            if action == "Stop":
                return 500, ""
            return 200, "<CurrentVolume>14</CurrentVolume>"

        with self.assertRaises(RuntimeError):
            self.exercise(reply)
        self.assertEqual("SetVolume", actions[-1][0])
        self.assertIn("<DesiredVolume>14</DesiredVolume>", actions[-1][1])
        self.assertIn("<DesiredVolume>13</DesiredVolume>", [b for a, b in actions if a == "SetVolume"][0])
