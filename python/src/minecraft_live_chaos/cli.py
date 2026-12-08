"""Command-line entry point for configuration validation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[3]


def _validate(config_path: Path, schema_path: Path) -> list[str]:
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [str(error)]

    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [error.message for error in sorted(validator.iter_errors(config), key=lambda item: list(item.path))]


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Minecraft Live Chaos JSON configuration.")
    parser.add_argument("--check-config", action="store_true", help="validate settings.json and rules.json")
    parser.add_argument("--config-dir", type=Path, default=ROOT / "config", help="directory containing JSON config")
    args = parser.parse_args()

    if not args.check_config:
        parser.error("no runtime integrations are implemented yet; use --check-config")

    files = (
        (args.config_dir / "settings.json", ROOT / "schemas" / "settings.schema.json"),
        (args.config_dir / "rules.json", ROOT / "schemas" / "rules.schema.json"),
    )
    errors: list[str] = []
    for config_path, schema_path in files:
        issues = _validate(config_path, schema_path)
        if issues:
            errors.extend(f"{config_path}: {issue}" for issue in issues)
        else:
            print(f"Valid: {config_path}")

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

