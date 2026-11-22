"""Test runner that keeps `manage.py test --parallel` readable when a test fails.

Python cannot send a traceback object from a worker process to the main process. Without the optional `tblib`
package, Django's parallel runner then stops with "cannot pickle 'traceback' object" and hides the real failure.
This runner turns the traceback into plain text first, so a failure is reported like in a normal run.
"""
import os
import subprocess
import sys
import traceback
from pathlib import Path

from django.test.runner import DiscoverRunner, ParallelTestSuite, RemoteTestResult, RemoteTestRunner


# Run a test probe with only the system variables it needs and explicit app settings.
def run_isolated_python(code, *args, **variables):
    system_keys = ("PATH", "SystemRoot", "SYSTEMROOT", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TEMP", "TMP")
    env = {name: os.environ[name] for name in system_keys if name in os.environ}
    env.update({name: value for name, value in variables.items() if value is not None})
    bootstrap = "from unittest.mock import patch\nwith patch('environ.Env.read_env'):\n    exec(" + repr(code) + ")"
    return subprocess.run([sys.executable, "-c", bootstrap, *args], cwd=Path(__file__).resolve().parents[1],
                          env=env, capture_output=True, text=True, timeout=90)


# Exception that carries the original error type, message and traceback as text; it can always be pickled.
class TextFailure(AssertionError):
    pass


# Replace the traceback in an exc_info tuple with a picklable copy of the same information.
def plain_error(err):
    kind, value, trace = err
    text = "".join(traceback.format_exception(kind, value, trace))
    failure = TextFailure if issubclass(kind, AssertionError) else RuntimeError
    return failure, failure(text), None


# Result collector used inside each worker process; sends failures without traceback objects.
class TextRemoteTestResult(RemoteTestResult):
    # Report a test error (an unexpected exception) as text.
    def addError(self, test, err):
        super().addError(test, plain_error(err))

    # Report a failed assertion as text.
    def addFailure(self, test, err):
        super().addFailure(test, plain_error(err))

    # Report a failed subTest as text; passing subtests carry no error.
    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, plain_error(err) if err is not None else None)


# Worker-side runner that uses the text-based result collector.
class TextRemoteTestRunner(RemoteTestRunner):
    resultclass = TextRemoteTestResult


# Parallel suite that starts workers with the text-based runner.
class TextParallelTestSuite(ParallelTestSuite):
    runner_class = TextRemoteTestRunner


# The project's test runner: Django's default, with failures that survive --parallel.
class ShipmarkTestRunner(DiscoverRunner):
    parallel_test_suite = TextParallelTestSuite
