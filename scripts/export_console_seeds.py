"""Export console seed files from the pipeline registry (same source as /internal/model-cards)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from speech_to_speech.pipeline.spec.model_cards import build_model_cards


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path, help="console/backend/app/seed_data")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    export = build_model_cards()
    (args.out_dir / "model_cards.json").write_text(
        json.dumps(export, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "param_schemas.json").write_text(
        json.dumps(
            {item["backendKey"]: item["paramSchema"] for item in export["backends"]},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
