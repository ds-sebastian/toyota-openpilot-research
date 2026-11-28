#!/usr/bin/env python3
"""Fail when a relative markdown link in README.md or docs/ points to a file that does not exist."""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def main() -> int:
  bad = []
  for md in [REPO / "README.md", REPO / "CONTRIBUTING.md", *sorted((REPO / "docs").glob("*.md"))]:
    for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", md.read_text()):
      if target.startswith(("http://", "https://", "mailto:")):
        continue
      if not (md.parent / target).exists():
        bad.append(f"{md.relative_to(REPO)}: {target}")
  print("\n".join(bad) or "all links resolve")
  return 1 if bad else 0


if __name__ == "__main__":
  sys.exit(main())
