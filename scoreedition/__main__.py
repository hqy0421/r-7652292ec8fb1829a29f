"""Start the desktop editor with the bundled synthetic score or a native project."""

import argparse
from pathlib import Path

from .ui import launch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", type=Path,
                        default=Path(__file__).resolve().parent.parent / "samples" / "reed-study.score.json")
    args = parser.parse_args()
    try:
        launch(args.project)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Cannot open project: {exc}\n")


if __name__ == "__main__":
    main()
