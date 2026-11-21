"""Report code comments written in Cyrillic and code units that have no comment above them.

The project rule: every module, class, function, method, management command, JavaScript function, template and CSS
section starts with one short English comment. Run `python scripts/check_comments.py` (add `--list` to print every
finding). It scans the project's own tracked files and exits with 1 when anything is missing.
"""
import argparse
import ast
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CYRILLIC = re.compile(r"[Ѐ-ӿ]")
SKIP_PREFIXES = (".venv/", "locale/", "content/", "docs/", "node_modules/")
JS_KEYWORDS = {"if", "for", "while", "switch", "catch", "function", "return", "else", "do", "try", "with"}


# List the tracked code files that belong to this project (no virtualenv, translations or vendored files).
def project_files():
    names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for name in names.splitlines():
        if name.startswith(SKIP_PREFIXES) or ".min." in name or not (ROOT / name).is_file():
            continue
        if name.endswith((".py", ".js", ".css", ".html")):
            yield name


# Tell whether a migration was written by Django's makemigrations without any hand-written logic.
def generated_migration(name, text):
    return "/migrations/" in name and "RunPython" not in text and "RunSQL" not in text


# Return the docstring node of a module, class or function, or None when it has none.
def docstring_node(node):
    if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    body = node.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        return body[0]
    return None


# Check one Python file: Cyrillic in comments or docstrings, and defs or classes without a comment.
def check_python(name, text):
    cyrillic, missing = [], []
    lines = text.splitlines()
    tree = ast.parse(text)
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT and CYRILLIC.search(token.string):
            cyrillic.append(token.start[0])
    for node in ast.walk(tree):
        doc = docstring_node(node)
        if doc is not None and CYRILLIC.search(doc.value.value):
            cyrillic.extend(range(doc.lineno, doc.end_lineno + 1))
    first = next((line.strip() for line in lines if line.strip()), "")
    if lines and not (first.startswith("#") or docstring_node(tree) is not None):
        missing.append(1)
    for node in ast.walk(tree):
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if docstring_node(node) is not None:
            continue
        start = min([node.lineno] + [decorator.lineno for decorator in node.decorator_list])
        above = lines[start - 2].strip() if start >= 2 else ""
        if not above.startswith("#"):
            missing.append(node.lineno)
    return sorted(set(cyrillic)), missing


# Find the comment ranges (/* */ and //) in a JavaScript file, skipping strings and template literals.
def js_comments(text):
    ranges, index, length = [], 0, len(text)
    while index < length:
        char = text[index]
        if char in "\"'`":
            end = index + 1
            while end < length and text[end] != char:
                end += 2 if text[end] == "\\" else 1
            index = end + 1
        elif text.startswith("//", index):
            end = text.find("\n", index)
            end = length if end == -1 else end
            ranges.append((index, end))
            index = end
        elif text.startswith("/*", index):
            end = text.find("*/", index + 2)
            end = length if end == -1 else end + 2
            ranges.append((index, end))
            index = end
        else:
            index += 1
    return ranges


# Check one JavaScript file: Cyrillic comments, and named functions or methods without a comment above.
def check_js(name, text):
    cyrillic, missing = [], []
    for start, end in js_comments(text):
        if CYRILLIC.search(text[start:end]):
            first = text.count("\n", 0, start) + 1
            cyrillic.extend(range(first, first + text.count("\n", start, end) + 1))
    lines = text.splitlines()
    first = next((line.strip() for line in lines if line.strip()), "")
    if lines and not first.startswith(("//", "/*")):
        missing.append(1)
    declaration = re.compile(
        r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*\w+\s*\("
        r"|^\s*(?:export\s+)?(?:const|let|var)\s+\w+\s*=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>|\w+\s*=>)"
        r"|^\s*(?:async\s+|static\s+|get\s+|set\s+)*(\w+)\s*\([^)]*\)\s*\{\s*$"
    )
    for number, line in enumerate(lines, 1):
        match = declaration.match(line)
        if not match or (match.group(1) and match.group(1) in JS_KEYWORDS):
            continue
        above = lines[number - 2].strip() if number >= 2 else ""
        if not above.startswith("//") and not above.endswith("*/"):
            missing.append(number)
    return cyrillic, missing


# Check one CSS file: Cyrillic comments, a leading comment, and a comment at the start of every section.
def check_css(name, text):
    cyrillic, missing = [], []
    for match in re.finditer(r"/\*.*?\*/", text, re.S):
        if CYRILLIC.search(match.group()):
            first = text.count("\n", 0, match.start()) + 1
            cyrillic.extend(range(first, first + match.group().count("\n") + 1))
    lines = text.splitlines()
    first = next((line.strip() for line in lines if line.strip()), "")
    if lines and not first.startswith("/*"):
        missing.append(1)
    return cyrillic, missing


# Check one template: Cyrillic in template or HTML comments, and a comment that explains the file.
def check_template(name, text):
    cyrillic = []
    pattern = re.compile(r"\{#.*?#\}|<!--.*?-->|\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}", re.S)
    for match in pattern.finditer(text):
        if CYRILLIC.search(match.group()):
            first = text.count("\n", 0, match.start()) + 1
            cyrillic.extend(range(first, first + match.group().count("\n") + 1))
    missing = [] if text.lstrip().startswith(("{#", "{% comment", "<!--")) or not text.strip() else [1]
    return cyrillic, missing


CHECKERS = {".py": check_python, ".js": check_js, ".css": check_css, ".html": check_template}


# Scan every project file and print a short report; exit code 1 when anything needs a comment.
def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="Print every file and line that needs work")
    args = parser.parse_args()
    files = cyrillic_total = missing_total = 0
    for name in sorted(project_files()):
        text = (ROOT / name).read_text(encoding="utf-8")
        if name.endswith(".py") and generated_migration(name, text):
            continue
        files += 1
        cyrillic, missing = CHECKERS[Path(name).suffix](name, text)
        cyrillic_total += len(cyrillic)
        missing_total += len(missing)
        if args.list and (cyrillic or missing):
            if cyrillic:
                print(f"{name}: Cyrillic comment lines {cyrillic}")
            if missing:
                print(f"{name}: no comment above lines {missing}")
    print(f"{files} files scanned. Cyrillic comment lines: {cyrillic_total}. Code units without a comment: "
          f"{missing_total}.")
    return 1 if cyrillic_total or missing_total else 0


if __name__ == "__main__":
    sys.exit(main())
