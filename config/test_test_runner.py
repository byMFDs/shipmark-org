"""Tests for the project test runner that keeps parallel failures readable."""
import pickle
import sys

from django.conf import settings
from django.test import SimpleTestCase

from config.test_runner import TextFailure, plain_error


# Check that a failure from a worker process can cross to the main process and still names its cause.
class PlainErrorTests(SimpleTestCase):
    # Capture a real exc_info tuple with a traceback, like unittest passes to the result.
    def capture(self, exception):
        try:
            raise exception
        except Exception:
            return sys.exc_info()

    # A failed assertion becomes a picklable failure that still shows the message and the test line.
    def test_assertion_is_picklable_and_keeps_details(self):
        kind, value, trace = pickle.loads(pickle.dumps(plain_error(self.capture(AssertionError("1 != 2")))))
        self.assertIs(kind, TextFailure)
        self.assertIsNone(trace)
        self.assertIn("1 != 2", str(value))
        self.assertIn("test_test_runner.py", str(value))

    # An unexpected error stays an error (not a failure) and keeps its original type name in the text.
    def test_error_stays_an_error(self):
        kind, value, _ = plain_error(self.capture(KeyError("missing")))
        self.assertIs(kind, RuntimeError)
        self.assertIn("KeyError", str(value))

    # The project settings select this runner for every test run.
    def test_settings_use_the_runner(self):
        self.assertEqual(settings.TEST_RUNNER, "config.test_runner.ShipmarkTestRunner")
