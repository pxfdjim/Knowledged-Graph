from __future__ import annotations

import argparse
import json

from .metrics import MetricConfig
from .pipeline import run_pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Heterogeneous explicit key-node pipeline.")
    parser.add_argument("run", nargs="?")
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--dataset-name", required=True)
    parser.add_argument("--pagerank-alpha", type=float, default=0.85)
    parser.add_argument("--pagerank-max-iter", type=int, default=200)
    parser.add_argument("--pagerank-tol", type=float, default=1.0e-8)
    parser.add_argument("--betweenness-sample-size", type=int, default=256)
    parser.add_argument("--top-k", type=int, default=50)
    args = parser.parse_args(argv)

    result = run_pipeline(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        dataset_name=args.dataset_name,
        config=MetricConfig(
            pagerank_alpha=args.pagerank_alpha,
            pagerank_max_iter=args.pagerank_max_iter,
            pagerank_tol=args.pagerank_tol,
            betweenness_sample_size=args.betweenness_sample_size,
            top_k=args.top_k,
        ),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0

