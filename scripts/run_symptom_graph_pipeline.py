"""
Run the symptom extraction and graph construction pipeline end-to-end.

Usage:
    python scripts/run_symptom_graph_pipeline.py
    python scripts/run_symptom_graph_pipeline.py --nrows 100 --min-score 2.0
    python scripts/run_symptom_graph_pipeline.py --nrows 100 --min-score 2.0 --run-name sample100_score2
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).parent.parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run symptom extraction and graph construction as one pipeline."
    )
    parser.add_argument(
        "--nrows",
        type=int,
        default=100,
        help="Number of discharge notes to process.",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=2.0,
        help="Minimum MetaMap score to keep during extraction.",
    )
    parser.add_argument(
        "--semantic-types",
        nargs="+",
        default=["sosy", "menp"],
        help="Allowed semantic types passed to extraction, e.g. sosy menp or sosy.",
    )
    parser.add_argument(
        "--use-metamap-negation",
        action="store_true",
        help="Pass --usecontext to MetaMapLite during extraction.",
    )
    parser.add_argument(
        "--skip-python-negation",
        action="store_true",
        help="Skip the custom Python negation filter after MetaMap extraction.",
    )
    parser.add_argument(
        "--min-node-frequency",
        type=int,
        default=2,
        help="Minimum note frequency for graph nodes.",
    )
    parser.add_argument(
        "--min-edge-weight",
        type=int,
        default=2,
        help="Minimum co-occurrence count for graph edges.",
    )
    parser.add_argument(
        "--max-visualize-nodes",
        type=int,
        default=30,
        help="Maximum number of nodes to show in the graph image.",
    )
    parser.add_argument(
        "--run-name",
        type=str,
        default=None,
        help="Optional folder name under results/pipeline_runs/.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Pass quiet mode through to the extraction step.",
    )
    parser.add_argument(
        "--skip-visualization",
        action="store_true",
        help="Skip PNG graph rendering and only write graph CSV outputs.",
    )
    return parser.parse_args()


def format_score(value: float) -> str:
    text = str(value)
    return text.replace(".", "p")


def run_command(command: list[str], env: dict[str, str] | None = None) -> None:
    print("\n$ " + " ".join(command))
    subprocess.run(command, cwd=PROJECT_ROOT, check=True, env=env)


def main() -> None:
    args = parse_args()

    if args.run_name:
        run_name = args.run_name
    else:
        run_name = (
            f"n{args.nrows}_score{format_score(args.min_score)}"
            f"_st{'-'.join(args.semantic_types)}"
            f"_mmneg{int(args.use_metamap_negation)}"
            f"_pyneg{int(not args.skip_python_negation)}"
            f"_node{args.min_node_frequency}_edge{args.min_edge_weight}"
        )

    run_dir = PROJECT_ROOT / "results" / "pipeline_runs" / run_name
    graph_dir = run_dir / "graph"
    run_dir.mkdir(parents=True, exist_ok=True)

    grouped_output = run_dir / "symptoms_extract.csv"
    detailed_output = run_dir / "symptoms_extract_detailed.csv"

    python_bin = sys.executable

    extract_command = [
        python_bin,
        "scripts/test_batch_extract.py",
        "--nrows",
        str(args.nrows),
        "--min-score",
        str(args.min_score),
        "--semantic-types",
        *args.semantic_types,
    ]
    if args.use_metamap_negation:
        extract_command.append("--use-metamap-negation")
    if args.skip_python_negation:
        extract_command.append("--skip-python-negation")
    extract_command.extend([
        "--output",
        str(grouped_output),
        "--detailed-output",
        str(detailed_output),
    ])
    if args.quiet:
        extract_command.append("--quiet")

    graph_command = [
        python_bin,
        "src/graph/build_graph.py",
        "--input",
        str(grouped_output),
        "--output-dir",
        str(graph_dir),
        "--min-node-frequency",
        str(args.min_node_frequency),
        "--min-edge-weight",
        str(args.min_edge_weight),
        "--max-visualize-nodes",
        str(args.max_visualize_nodes),
    ]
    if args.skip_visualization:
        graph_command.append("--skip-visualization")

    graph_env = os.environ.copy()
    graph_env.setdefault("MPLCONFIGDIR", "/tmp/mpl")

    print("=" * 80)
    print("SYMPTOM GRAPH PIPELINE")
    print("=" * 80)
    print(f"Run directory: {run_dir}")
    print(f"nrows: {args.nrows}")
    print(f"min_score: {args.min_score}")
    print(f"semantic_types: {', '.join(args.semantic_types)}")
    print(f"use_metamap_negation: {args.use_metamap_negation}")
    print(f"skip_python_negation: {args.skip_python_negation}")
    print(f"min_node_frequency: {args.min_node_frequency}")
    print(f"min_edge_weight: {args.min_edge_weight}")

    run_command(extract_command)
    run_command(graph_command, env=graph_env)

    print("\n" + "=" * 80)
    print("PIPELINE COMPLETE")
    print("=" * 80)
    print(f"Grouped extraction: {grouped_output}")
    print(f"Detailed extraction: {detailed_output}")
    print(f"Graph directory: {graph_dir}")


if __name__ == "__main__":
    main()
