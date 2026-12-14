#!/usr/bin/env python3
"""Keep Mermaid blocks in Markdown identical to their sources in diagrams/.

A block is linked to its source by a marker line:

    <!-- diagram: diagrams/name.mmd -->
    ```mermaid
    ...
    ```

Usage: diagrams.py sync   # copy sources into the Markdown files
       diagrams.py check  # fail if a block differs, is unlinked, or a source is unused
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLOCK = re.compile(r"<!-- diagram: (\S+) -->\n```mermaid\n(.*?)```", re.S)


def main(mode: str) -> int:
    errors, used = [], set()
    for doc in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
        text = doc.read_text()

        def fill(match: re.Match) -> str:
            name, body = match.group(1), match.group(2)
            used.add(name)
            source = (ROOT / name).read_text().rstrip("\n") + "\n"
            if mode == "check" and body != source:
                errors.append(f"{doc.name}: block differs from {name}")
            return f"<!-- diagram: {name} -->\n```mermaid\n{source}```"

        updated = BLOCK.sub(fill, text)
        if mode == "sync" and updated != text:
            doc.write_text(updated)
        if text.count("```mermaid") != len(BLOCK.findall(text)):
            errors.append(f"{doc.name}: mermaid block without a diagram marker")

    for source in sorted((ROOT / "diagrams").glob("*.mmd")):
        if f"diagrams/{source.name}" not in used:
            errors.append(f"{source.name}: not embedded in any document")

    print("\n".join(errors) or f"{len(used)} diagrams in {mode} with documents")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "check"))
