"""Recognise secret keys in public code by their published formats, and mask them before anything is stored."""
import base64
import hashlib
import json
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class KeyType:
    """A recognisable kind of secret: its name and how bad it is to have it in public code."""

    slug: str
    name: str
    pattern: re.Pattern
    severity: str


# Compile a pattern once.
def _p(regex):
    return re.compile(regex)


KEY_TYPES = (
    KeyType("openai", "OpenAI API key",
            _p(r"\bsk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{40,}|\bsk-[A-Za-z0-9]{20}T3BlbkFJ[A-Za-z0-9]{20}\b"),
            "critical"),
    KeyType("anthropic", "Anthropic API key", _p(r"\bsk-ant-(?:api|admin)\d{2}-[A-Za-z0-9_-]{80,}"), "critical"),
    KeyType("openrouter", "OpenRouter API key", _p(r"\bsk-or-v1-[0-9a-f]{64}\b"), "critical"),
    KeyType("groq", "Groq API key", _p(r"\bgsk_[A-Za-z0-9]{48,}\b"), "critical"),
    KeyType("xai", "xAI API key", _p(r"\bxai-[A-Za-z0-9]{70,}"), "critical"),
    KeyType("replicate", "Replicate API token", _p(r"\br8_[A-Za-z0-9]{37}\b"), "critical"),
    KeyType("huggingface", "Hugging Face token", _p(r"\bhf_[A-Za-z0-9]{34,}\b"), "high"),
    KeyType("stripe-live", "Stripe live secret key", _p(r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}"), "critical"),
    KeyType("stripe-test", "Stripe test secret key", _p(r"\b(?:sk|rk)_test_[A-Za-z0-9]{20,}"), "medium"),
    KeyType("aws", "AWS access key ID", _p(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "high"),
    KeyType("github", "GitHub token",
            _p(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{82}\b"), "critical"),
    KeyType("supabase-secret", "Supabase secret key", _p(r"\bsb_secret_[A-Za-z0-9_-]{20,}"), "critical"),
    KeyType("slack-token", "Slack token", _p(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"), "high"),
    KeyType("slack-webhook", "Slack webhook URL",
            _p(r"https://hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]+"), "medium"),
    KeyType("discord-webhook", "Discord webhook URL",
            _p(r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]{20,}"), "medium"),
    KeyType("telegram", "Telegram bot token", _p(r"\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b"), "high"),
    KeyType("sendgrid", "SendGrid API key", _p(r"\bSG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}\b"), "high"),
    KeyType("resend", "Resend API key", _p(r"\bre_[A-Za-z0-9]{8,}_[A-Za-z0-9]{16,}\b"), "high"),
    KeyType("private-key", "Private key",
            _p(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"), "critical"),
    KeyType("database-url", "Database connection string with a password",
            _p(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|rediss)://[^\s:/@\"'`]+:[^\s@\"'`]{3,}@[^\s/\"'`]+"),
            "critical"),
)

GOOGLE_KEY = _p(r"\bAIza[0-9A-Za-z_-]{35}\b")
JWT = _p(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{16,}")
GEMINI_HINT = "generativelanguage.googleapis.com"
SUPABASE_SERVICE = KeyType("supabase-service-role", "Supabase service_role key", JWT, "critical")
GEMINI = KeyType("gemini", "Google Gemini API key", GOOGLE_KEY, "critical")
GOOGLE = KeyType("google", "Google API key", GOOGLE_KEY, "low")


@dataclass(frozen=True)
class Hit:
    """One secret found in one file; `masked` and `fingerprint` are the only forms that leave this module."""

    key_type: KeyType
    masked: str
    fingerprint: str
    location: str


def mask(value):
    """Show only the first 4 and last 4 characters of a secret; short values show 2 characters at most.

    Everything stored or displayed goes through here. A private key shows no characters of its body at all, and
    a connection string is masked without its password.
    """
    if value.startswith("-----BEGIN"):
        return value.strip("-").strip()  # "BEGIN RSA PRIVATE KEY": the marker line, not the key body
    if "://" in value and "@" in value:
        scheme, rest = value.split("://", 1)
        user = rest.split("@", 1)[0].split(":", 1)[0]
        host = rest.rsplit("@", 1)[1]
        value = f"{scheme}://{user}@{host}"
    if len(value) <= 16:
        return value[:2] + "…"
    return f"{value[:4]}…{value[-4:]}"


# A stable, non-reversible id for a secret, so the same key is recognised across checks without keeping it.
def secret_fingerprint(slug, value):
    return f"{slug}:" + hashlib.sha256(f"{slug}\0{value}".encode()).hexdigest()[:16]


# Decode a JWT payload without checking the signature (only the role is read); None if unreadable.
def jwt_claims(token):
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload.encode()))
    except (IndexError, ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


# Skip documentation examples such as postgres://user:password@localhost.
def _looks_like_placeholder(url):
    lowered = url.lower()
    return any(word in lowered for word in (
        "user:pass", "username:password", ":password@", "localhost", "127.0.0.1", "example", "<", "${", "your_",
    ))


def find_secrets(text, location):
    """Every secret recognised in `text`, deduplicated, as Hit objects that carry masked values only."""
    hits = {}

    # Record one hit unless the same key was already seen.
    def add(key_type, value):
        fingerprint = secret_fingerprint(key_type.slug, value)
        hits.setdefault(fingerprint, Hit(key_type, mask(value), fingerprint, location))

    for key_type in KEY_TYPES:
        for match in key_type.pattern.finditer(text):
            value = match.group(0)
            if key_type.slug == "database-url" and _looks_like_placeholder(value):
                continue
            add(key_type, value)
    for match in JWT.finditer(text):
        claims = jwt_claims(match.group(0))
        if claims and claims.get("role") == "service_role":
            add(SUPABASE_SERVICE, match.group(0))
    google_type = GEMINI if GEMINI_HINT in text else GOOGLE
    for match in GOOGLE_KEY.finditer(text):
        add(google_type, match.group(0))
    return list(hits.values())
