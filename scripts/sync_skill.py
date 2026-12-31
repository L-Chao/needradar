"""Keep the Claude Code project entry usable on checkouts without symlinks."""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".agents/skills/needradar/SKILL.md"
TARGET = ROOT / ".claude/skills/needradar/SKILL.md"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Only verify the two entries")
    args = parser.parse_args()
    if TARGET.parent.is_symlink() or TARGET.is_symlink():
        parser.error("Claude Code needs a regular directory and file")
    text = SOURCE.read_text(encoding="utf8")
    if args.check:
        if not TARGET.is_file() or TARGET.read_text(encoding="utf8") != text:
            parser.error("Run python scripts/sync_skill.py to refresh the Claude Code entry")
        return
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text, encoding="utf8")


if __name__ == "__main__":
    main()
