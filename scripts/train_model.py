from __future__ import annotations

import argparse
import json

from app.modeling import train_and_save


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the PulsePay retry-success model on synthetic data")
    parser.add_argument("--rows", type=int, default=30_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--model-dir", default="models")
    args = parser.parse_args()
    metrics = train_and_save(rows=args.rows, seed=args.seed, model_dir=args.model_dir)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
