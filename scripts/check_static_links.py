"""Check that local assets named by Django templates and CSS exist in static/."""
import ast
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from django.template.base import Lexer, TokenType

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import branding  # noqa: E402

ASSET_TAGS = {"static", "static_v", "inline_svg", "icon"}
ASSET_SUFFIXES = {".png", ".jpg", ".jpeg", ".svg", ".ico", ".webp", ".avif", ".gif", ".woff", ".woff2", ".ttf", ".otf"}
CSS_REFERENCES = re.compile(r'''url\(\s*["']?([^"')]+)["']?\s*\)|@import\s+["']([^"']+)["']''', re.I)


# Read the profile link icon names without starting Django or loading local settings.
def link_icons():
    module = ast.parse((ROOT / "accounts" / "links.py").read_text(encoding="utf-8"))
    for item in module.body:
        if isinstance(item, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "ICONS"
                                                for target in item.targets):
            return tuple(ast.literal_eval(value) for value in item.value.values)
    raise ValueError("Profile link icon map is missing from accounts/links.py")


# Resolve the literal or known dynamic argument used by a static template tag.
def tag_paths(tag, argument):
    if argument.startswith(("'", '"')):
        values = (ast.literal_eval(argument),)
    elif argument.startswith("brand."):
        values = (getattr(branding, argument.removeprefix("brand.")),)
    elif argument == "mark.glyph":
        values = ("badge-official", "badge-moderator")
    elif argument == "link.kind|link_icon:link.url":
        values = link_icons()
    else:
        raise ValueError(f"cannot resolve {tag} {argument}")
    return tuple(f"icons/{value}.svg" if tag == "icon" else value for value in values)


# Resolve a local URL while ignoring remote assets, data URLs and in-page anchors.
def local_asset(url, relative_to):
    parts = urlsplit(url.strip())
    if parts.scheme or parts.netloc or not parts.path:
        return None
    path = unquote(parts.path)
    if path.startswith("/static/"):
        return ROOT / "static" / path.removeprefix("/static/")
    if not path.startswith("/"):
        return relative_to / path
    return None


# Collect literal image and font URLs that are written directly in HTML attributes.
class HTMLAssets(HTMLParser):
    # Store each URL beside its template line for useful error messages.
    def __init__(self):
        super().__init__()
        self.references = []

    # Find local asset paths in attributes, including each candidate in srcset.
    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name not in {"href", "src", "srcset", "poster"} or not value or "{" in value:
                continue
            urls = [candidate.strip().split()[0] for candidate in value.split(",") if candidate.strip()] if (
                name == "srcset" and not value.startswith("data:")
            ) else [value]
            for url in urls:
                path = urlsplit(url).path
                if path.startswith("/static/") or Path(path).suffix.lower() in ASSET_SUFFIXES:
                    self.references.append((self.getpos()[0], url))


# Read a template's static tags and direct asset attributes, skipping Django comments.
def template_references(source):
    parser = HTMLAssets()
    in_comment = False
    for token in Lexer(source).tokenize():
        if token.token_type == TokenType.BLOCK:
            words = token.split_contents()
            if words[0] in {"comment", "endcomment"}:
                in_comment = words[0] == "comment"
            elif not in_comment and words[0] in ASSET_TAGS:
                try:
                    for path in tag_paths(*words[:2]):
                        yield token.lineno, path
                except (TypeError, ValueError, AttributeError) as error:
                    raise ValueError(f"line {token.lineno}: {error}") from error
        if not in_comment and token.token_type == TokenType.TEXT:
            parser.feed(token.contents)
        else:
            # Keep line numbers even when the token is not literal HTML.
            parser.feed("\n" * token.contents.count("\n"))
    parser.close()
    yield from parser.references


# Read relative CSS URLs and imports while retaining their source line numbers.
def css_references(source):
    source = re.sub(r"/\*.*?\*/", lambda match: "\n" * match[0].count("\n"), source, flags=re.S)
    for match in CSS_REFERENCES.finditer(source):
        yield source.count("\n", 0, match.start()) + 1, match[1] or match[2]


# Report every missing path and exit nonzero when any references are broken.
def main():
    static = ROOT / "static"
    checked = set()
    problems = []
    for folder, pattern, references in (
        (ROOT / "templates", "*.html", template_references),
        (ROOT / "templates", "*.txt", template_references),
        (static, "*.css", css_references),
    ):
        for path in sorted(folder.rglob(pattern)):
            try:
                for line, url in references(path.read_text(encoding="utf-8")):
                    asset = local_asset(url, path.parent if path.suffix == ".css" else static)
                    if asset is None:
                        continue
                    asset = asset.resolve()
                    checked.add(asset)
                    if not asset.is_relative_to(static) or not asset.is_file():
                        problems.append(f"{path.relative_to(ROOT)}:{line}: missing or outside static/: {url}")
            except ValueError as error:
                problems.append(f"{path.relative_to(ROOT)}: {error}")
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"Checked {len(checked)} static assets, {len(problems)} problems.")
    return bool(problems)


if __name__ == "__main__":
    raise SystemExit(main())
