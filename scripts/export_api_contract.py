"""Export a deterministic JSON Schema bundle of Dot's core wire API DTOs (item 2934).

Web JS, Swift ``DotEngine``, and future native clients share these wire shapes. Exporting them from the Python
Pydantic models gives every client a single machine-readable source of truth for codegen and drift checks.

Usage: uv run python scripts/export_api_contract.py [--out PATH]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from dotagent import __version__
from dotagent.server.views import HealthView, StatusView
from dotagent.store.models import (
    AgentRecord,
    ApprovalRecord,
    EventRecord,
    RuleRecord,
    RunRecord,
    ScheduleRecord,
    ThreadRecord,
)

CONTRACT_MODELS: tuple[type[BaseModel], ...] = (
    HealthView,
    StatusView,
    ThreadRecord,
    RunRecord,
    EventRecord,
    ApprovalRecord,
    ScheduleRecord,
    AgentRecord,
    RuleRecord,
)


def build_contract_bundle() -> dict[str, Any]:
    """Build a deterministic JSON Schema bundle for :data:`CONTRACT_MODELS`."""
    return {
        "schema_version": 1,
        "dot_version": __version__,
        "models": {model.__name__: model.model_json_schema() for model in CONTRACT_MODELS},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Dot's core wire API JSON Schema bundle.")
    parser.add_argument("--out", type=Path, default=None, help="Output JSON file path (default: stdout).")
    args = parser.parse_args()
    rendered: str = json.dumps(build_contract_bundle(), indent=2, sort_keys=True) + "\n"
    if args.out is None:
        print(rendered, end="")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
