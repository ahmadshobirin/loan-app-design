#!/usr/bin/env python3
"""Cross-document checks: endpoints, error codes, topics, screen IDs and links."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
DIAGRAMS = sorted((ROOT / "diagrams").glob("*.mmd"))
SPEC = (ROOT / "api/openapi.yaml").read_text()
METHODS = "GET|POST|PATCH|PUT|DELETE"
errors = []


def read(name):
    return (ROOT / "docs" / name).read_text()


def normalise(path):
    return re.sub(r"\{\w+\}", "{}", path)


def anchors(path):
    text = re.sub(r"```.*?```", "", path.read_text(), flags=re.S)
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-")
            for h in re.findall(r"^#+ (.+)$", text, re.M)}


# Endpoints: OpenAPI, the tables in 04, and every mention elsewhere
spec_ops, current = set(), None
for line in SPEC.split("\ncomponents:")[0].splitlines():
    if path := re.match(r"  (/\S+):$", line):
        current = normalise(path[1])
    elif method := re.match(r"    (get|post|patch|put|delete):$", line):
        spec_ops.add((method[1].upper(), current))
table_ops = {(m, normalise(p)) for m, p in
             re.findall(rf"^\| ({METHODS}) \| `(/[^`]+)` \|", read("04-api-design.md"), re.M)}
for op in sorted(spec_ops ^ table_ops):
    errors.append(f"endpoint only in {'OpenAPI' if op in spec_ops else '04 tables'}: {op[0]} {op[1]}")
for file in DOCS + DIAGRAMS:
    for method, path in re.findall(rf"\b({METHODS}) (/[\w\-/{{}}]+)", file.read_text()):
        if (method, normalise(path)) not in spec_ops:
            errors.append(f"{file.name}: unknown endpoint {method} {path}")

# Error codes: the table in 04 equals the OpenAPI enum
enum = set(re.findall(r"^        - ([A-Z_]+)$", SPEC.split("    ErrorCode:")[1].split("    Password:")[0], re.M))
table = set(re.findall(r"^\| `([A-Z_]+)` \| \d{3} \|", read("04-api-design.md"), re.M))
for code in sorted(enum ^ table):
    errors.append(f"error code only in {'OpenAPI' if code in enum else '04 table'}: {code}")

# Kafka topics: every dotted event name is declared in 01
topics = set(re.findall(r"^\| `([a-z_]+\.[a-z_]+)` \| `[\w-]+-svc` \|", read("01-architecture.md"), re.M))
event = re.compile(r"\b(?:user|kyc|loan|installment|payment)\.(?:registered|submitted|verified|rejected|"
                   r"review_required|approved|disbursed|due|received)\b")
for file in DOCS + DIAGRAMS:
    for name in sorted(set(event.findall(file.read_text())) - topics):
        errors.append(f"{file.name}: undeclared topic {name}")

# Screens: the list in 02 matches the sections in 05
listed = set(re.findall(r"^\| (SCR-\d\d) \|", read("02-screen-flow.md"), re.M))
described = set(re.findall(r"^## (SCR-\d\d) ", read("05-screen-behavior.md"), re.M))
for screen in sorted(listed ^ described):
    errors.append(f"screen only in {'02' if screen in listed else '05'}: {screen}")
for file in DOCS + DIAGRAMS:
    for screen in sorted(set(re.findall(r"SCR-\d\d", file.read_text())) - listed):
        errors.append(f"{file.name}: unknown screen {screen}")

# Relative links and anchors
for doc in DOCS:
    for target, anchor in re.findall(r"\]\(([^)#:]*)(?:#([^)]+))?\)", doc.read_text()):
        path = (doc.parent / target).resolve() if target else doc
        if not path.exists():
            errors.append(f"{doc.name}: broken link {target}")
        elif anchor and anchor not in anchors(path):
            errors.append(f"{doc.name}: broken anchor {target}#{anchor}")

print("\n".join(errors) or
      f"consistent: {len(spec_ops)} endpoints, {len(enum)} error codes, {len(topics)} topics, {len(listed)} screens")
sys.exit(1 if errors else 0)
