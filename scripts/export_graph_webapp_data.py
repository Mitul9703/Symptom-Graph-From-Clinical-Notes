"""
Export Python-built graph CSV outputs into a single JSON file for the web app.

Usage:
    python scripts/export_graph_webapp_data.py
    python scripts/export_graph_webapp_data.py --run-dir results/final_symptom_graph_7820_notes
"""
import argparse
import json
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).parent.parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export graph CSVs to graph_webapp/public/data/symptom-graph.json."
    )
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("results/final_symptom_graph_7820_notes"),
        help="Run directory containing graph outputs.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("graph_webapp/public/data/symptom-graph.json"),
        help="JSON file to write for the web app.",
    )
    return parser.parse_args()


def resolve_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def main() -> None:
    args = parse_args()

    run_dir = resolve_path(args.run_dir)
    output_path = resolve_path(args.output)
    node_csv = run_dir / "graph" / "symptom_node_list.csv"
    edge_csv = run_dir / "graph" / "symptom_edge_list.csv"

    if not node_csv.exists():
        raise FileNotFoundError(f"Missing node CSV: {node_csv}")
    if not edge_csv.exists():
        raise FileNotFoundError(f"Missing edge CSV: {edge_csv}")

    node_df = pd.read_csv(node_csv)
    edge_df = pd.read_csv(edge_csv)

    payload = {
        "metadata": {
            "runName": run_dir.name,
            "nodeCount": int(len(node_df)),
            "edgeCount": int(len(edge_df)),
            "sourceNodeCsv": str(node_csv.relative_to(PROJECT_ROOT)),
            "sourceEdgeCsv": str(edge_csv.relative_to(PROJECT_ROOT)),
        },
        "nodes": [
            {
                "id": row["cui"],
                "label": row["label"],
                "noteFrequency": int(row["note_frequency"]),
                "weightedDegree": int(row["weighted_degree"]),
            }
            for _, row in node_df.iterrows()
        ],
        "edges": [
            {
                "id": f"{row['source_cui']}__{row['target_cui']}",
                "source": row["source_cui"],
                "target": row["target_cui"],
                "weight": int(row["weight"]),
                "jaccard": float(row["jaccard"]),
                "lift": float(row["lift"]),
                "sourceLabel": row["source_label"],
                "targetLabel": row["target_label"],
                "sourceNoteFrequency": int(row["source_note_frequency"]),
                "targetNoteFrequency": int(row["target_note_frequency"]),
            }
            for _, row in edge_df.iterrows()
        ],
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"Web app graph JSON saved to: {output_path}")
    print(f"Nodes exported: {len(payload['nodes'])}")
    print(f"Edges exported: {len(payload['edges'])}")


if __name__ == "__main__":
    main()
