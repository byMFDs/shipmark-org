"""The shape of a finding and the severity scale. Findings hold codes and neutral data, never display text."""
import hashlib
from dataclasses import asdict, dataclass, field

from django.utils.translation import gettext_lazy as _

SEVERITIES = ("critical", "high", "medium", "low", "info")
SEVERITY_RANK = {name: index for index, name in enumerate(SEVERITIES)}
SEVERITY_LABELS = {
    "critical": _("Critical"),
    "high": _("High"),
    "medium": _("Medium"),
    "low": _("Low"),
    "info": _("Note"),
}
# Shown next to each severity so a non-expert knows what to do with it.
SEVERITY_ADVICE = {
    "critical": _("Fix today. Someone can already misuse this."),
    "high": _("Fix this week. It is a real opening for an attacker."),
    "medium": _("Fix soon. It makes attacks or abuse easier."),
    "low": _("Worth fixing when you next deploy."),
    "info": _("For your information; nothing is broken."),
}


@dataclass
class Finding:
    """One problem: its check, severity, a message code, neutral parameters and masked evidence.

    `code` selects the texts in sitecheck/present.py, so what is stored in the database stays language-neutral.
    `evidence` holds short technical strings (masked keys, header names, paths): never a full secret.
    """

    check: str
    severity: str
    code: str
    params: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    location: str = ""
    fingerprint: str = ""

    # Default the fingerprint, which links the same problem across re-checks.
    def __post_init__(self):
        if not self.fingerprint:
            self.fingerprint = f"{self.check}:{self.code}"

    # A plain dict for the JSON column.
    def to_dict(self):
        return asdict(self)


# Most severe first; ties keep the order the checks produced them.
def sort_findings(findings):
    return sorted(findings, key=lambda item: SEVERITY_RANK.get(item["severity"], 9))


# A {severity: count} dict with every severity present, zeros included.
def count_by_severity(findings):
    counts = dict.fromkeys(SEVERITIES, 0)
    for item in findings:
        counts[item["severity"]] = counts.get(item["severity"], 0) + 1
    return counts


# A hash of the problems found, so two checks can be compared without looking at their text.
def findings_hash(findings, error=""):
    prints = sorted(item["fingerprint"] for item in findings)
    return hashlib.sha256("\n".join([error, *prints]).encode()).hexdigest()
