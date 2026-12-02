"""Run one whole check of one host and return a JSON-ready result."""
import time
from dataclasses import dataclass, field

from .analyse import analyse
from .collect import Collector
from .findings import count_by_severity, sort_findings
from .stack import detect_stack

# Fetch error codes that mean "this check never saw the site", with the reason code stored for the owner.
UNREACHABLE_CODES = {"dns", "private_ip", "timeout", "connect", "host_not_allowed", "too_many_redirects",
                     "invalid_url", "scheme", "port", "credentials", "encoding", "too_large"}


class Unreachable(Exception):
    """The homepage could not be fetched, so there is nothing to report. `code` is a short reason code."""

    # Keep the reason code.
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass
class Result:
    """What a check produced; every field is JSON-serialisable for the SiteCheck model."""

    findings: list
    counts: dict
    stack: str
    files_checked: int
    duration_ms: int
    timed_out: bool = False
    notes: list = field(default_factory=list)


def scan(host, *, fetch=None):
    """Check one host (the verified domain of a project) and return a Result, or raise Unreachable.

    `host` always comes from the database, never from a request. `fetch` is replaced by canned answers in tests.
    """
    started = time.monotonic()
    collected = Collector(host, fetch=fetch).run()
    if collected.home is None:
        code = collected.home_error or "connect"
        raise Unreachable(code if code in UNREACHABLE_CODES else "connect")
    findings = sort_findings([finding.to_dict() for finding in analyse(collected)])
    return Result(
        findings=findings,
        counts=count_by_severity(findings),
        stack=detect_stack(collected.home),
        files_checked=1 + len(collected.scripts) + len(collected.styles),
        duration_ms=int((time.monotonic() - started) * 1000),
        timed_out=collected.timed_out,
        notes=["timed_out"] if collected.timed_out else [],
    )
