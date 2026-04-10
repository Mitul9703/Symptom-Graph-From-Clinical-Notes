"""
Apply the shared curated symptom vocabulary filter to an existing run directory.

This rewrites:
- grouped note-level symptom CSV
- detailed mention-level symptom CSV
- graph outputs

Usage:
    python scripts/apply_curated_symptom_filter.py
    python scripts/apply_curated_symptom_filter.py --run-dir results/final_symptom_graph_7820_notes
"""
import argparse
import subprocess
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).parent.parent

sys.path.insert(0, str(PROJECT_ROOT))

from src.vocabulary.curated_filter import (  # noqa: E402
    EXCLUDED_SYMPTOM_CUIS,
    filter_detailed_symptom_df,
    filter_grouped_symptom_df,
    write_exclusion_report,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Apply the curated symptom filter to an existing results run."
    )
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("results/final_symptom_graph_7820_notes"),
        help="Run directory containing grouped and detailed symptom outputs.",
    )
    parser.add_argument(
        "--min-node-frequency",
        type=int,
        default=2,
        help="Node-frequency threshold for rebuilding the graph.",
    )
    parser.add_argument(
        "--min-edge-weight",
        type=int,
        default=2,
        help="Edge-support threshold for rebuilding the graph.",
    )
    return parser.parse_args()


def resolve_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def main() -> None:
    args = parse_args()
    run_dir = resolve_path(args.run_dir)

    grouped_path = run_dir / "symptom_notes_grouped.csv"
    detailed_path = run_dir / "symptom_mentions_detailed.csv"
    graph_dir = run_dir / "graph"
    exclusion_report = run_dir / "curated_symptom_exclusions.csv"

    if not grouped_path.exists():
        raise FileNotFoundError(f"Missing grouped symptom file: {grouped_path}")
    if not detailed_path.exists():
        raise FileNotFoundError(f"Missing detailed symptom file: {detailed_path}")

    grouped_df = pd.read_csv(grouped_path)
    detailed_df = pd.read_csv(detailed_path)

    original_grouped_notes = len(grouped_df)
    original_detailed_rows = len(detailed_df)

    filtered_detailed_df = filter_detailed_symptom_df(detailed_df)
    filtered_grouped_df = filter_grouped_symptom_df(grouped_df)

    filtered_detailed_df.to_csv(detailed_path, index=False)
    filtered_grouped_df.to_csv(grouped_path, index=False)
    write_exclusion_report(exclusion_report)

    graph_command = [
        sys.executable,
        "src/graph/build_graph.py",
        "--input",
        str(grouped_path),
        "--output-dir",
        str(graph_dir),
        "--min-node-frequency",
        str(args.min_node_frequency),
        "--min-edge-weight",
        str(args.min_edge_weight),
        "--skip-visualization",
    ]
    subprocess.run(graph_command, cwd=PROJECT_ROOT, check=True)

    print("=" * 80)
    print("CURATED SYMPTOM FILTER APPLIED")
    print("=" * 80)
    print(f"Run directory: {run_dir}")
    print(f"Excluded concept count: {len(EXCLUDED_SYMPTOM_CUIS)}")
    print(f"Grouped notes: {original_grouped_notes} -> {len(filtered_grouped_df)}")
    print(f"Detailed rows: {original_detailed_rows} -> {len(filtered_detailed_df)}")
    print(f"Exclusion report: {exclusion_report}")


if __name__ == "__main__":
    main()
