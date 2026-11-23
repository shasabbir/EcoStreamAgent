"""Minimal command-line entry point for validation and provenance inspection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .models import RunManifest
from .provenance import sha256_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ecostream")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate-manifest", help="validate a run manifest")
    validate.add_argument("path", type=Path)
    digest = subparsers.add_parser("sha256", help="hash a file")
    digest.add_argument("path", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "validate-manifest":
        RunManifest.model_validate(json.loads(args.path.read_text(encoding="utf-8")))
        print("valid")
        return 0
    if args.command == "sha256":
        print(sha256_file(args.path))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
