from __future__ import annotations

import argparse
import json

from .metrics import MatrixPGTSPRConfig
from .pipeline import run_pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Matrix-optimized projection-guided topic-sensitive PageRank.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser("run")
    run.add_argument("--input-dir", required=True)
    run.add_argument("--dataset-name", required=True)
    run.add_argument("--projection-root", required=True)
    run.add_argument("--output-dir", required=True)
    run.add_argument("--pagerank-alpha", type=float, default=0.85)
    run.add_argument("--pagerank-max-iter", type=int, default=200)
    run.add_argument("--pagerank-tol", type=float, default=1.0e-8)
    run.add_argument("--teleport-blend-beta", type=float, default=0.35)
    run.add_argument("--top-k", type=int, default=20)
    run.add_argument("--projection-weight-person", type=float, default=3.0)
    run.add_argument("--projection-weight-event", type=float, default=3.0)
    run.add_argument("--projection-weight-topic", type=float, default=3.0)
    run.add_argument("--projection-weight-core", type=float, default=1.0)
    run.add_argument("--transition-lambda", type=float, default=1.75)
    run.add_argument("--core-blend-gamma", type=float, default=0.50)
    run.add_argument("--same-type-bonus", type=float, default=0.20)

    args = parser.parse_args(argv)
    result = run_pipeline(
        input_dir=args.input_dir,
        projection_root=args.projection_root,
        output_dir=args.output_dir,
        dataset_name=args.dataset_name,
        config=MatrixPGTSPRConfig(
            pagerank_alpha=args.pagerank_alpha,
            pagerank_max_iter=args.pagerank_max_iter,
            pagerank_tol=args.pagerank_tol,
            teleport_blend_beta=args.teleport_blend_beta,
            top_k=args.top_k,
            projection_weight_person=args.projection_weight_person,
            projection_weight_event=args.projection_weight_event,
            projection_weight_topic=args.projection_weight_topic,
            projection_weight_core=args.projection_weight_core,
            transition_lambda=args.transition_lambda,
            core_blend_gamma=args.core_blend_gamma,
            same_type_bonus=args.same_type_bonus,
        ),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
