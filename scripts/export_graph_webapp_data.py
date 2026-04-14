"""
Export Python-built graph CSV outputs into a single JSON file for the web app.

Usage:
    python scripts/export_graph_webapp_data.py
    python scripts/export_graph_webapp_data.py --run-dir results/final_symptom_graph_44k_processed_notes
"""
import argparse
import ast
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
        default=Path("results/final_symptom_graph_44k_processed_notes"),
        help="Run directory containing graph outputs.",
    )
    parser.add_argument(
        "--bundle-json",
        type=Path,
        default=Path("results/backbone_analysis_bundle/symptom_analysis_bundle.json"),
        help="Optional symptom analysis bundle JSON to enrich node metadata.",
    )
    parser.add_argument(
        "--cluster-summary",
        type=Path,
        default=Path(
            "community_detection/runs/backbone_louvain_jaccard_edge2_alpha0p2/cluster_summary.csv"
        ),
        help="Optional cluster summary CSV for cluster legend metadata.",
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


def load_bundle_map(bundle_path: Path) -> dict[str, dict]:
    if not bundle_path.exists():
        return {}

    bundle_rows = json.loads(bundle_path.read_text(encoding="utf-8"))
    return {
        row["cui"]: row
        for row in bundle_rows
        if isinstance(row, dict) and row.get("cui")
    }


def normalize_graph_neighbors(neighbors: list[dict] | None) -> list[dict]:
    normalized = []
    for neighbor in neighbors or []:
        if not isinstance(neighbor, dict):
            continue
        normalized.append(
            {
                "neighborCui": neighbor.get("neighbor_cui"),
                "neighborLabel": neighbor.get("neighbor_label"),
                "weight": (
                    int(neighbor["weight"])
                    if neighbor.get("weight") is not None
                    else None
                ),
                "jaccard": (
                    float(neighbor["jaccard"])
                    if neighbor.get("jaccard") is not None
                    else None
                ),
                "lift": (
                    float(neighbor["lift"])
                    if neighbor.get("lift") is not None
                    else None
                ),
            }
        )
    return normalized


def normalize_embedding_neighbors(neighbors: list[dict] | None) -> list[dict]:
    normalized = []
    for neighbor in neighbors or []:
        if not isinstance(neighbor, dict):
            continue
        normalized.append(
            {
                "neighborCui": neighbor.get("neighbor_cui"),
                "neighborLabel": neighbor.get("neighbor_label"),
                "cosineSimilarity": (
                    float(neighbor["cosine_similarity"])
                    if neighbor.get("cosine_similarity") is not None
                    else None
                ),
            }
        )
    return normalized


def parse_top_labels(value: str) -> list[str]:
    if not value:
        return []
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed]


def load_cluster_summaries(summary_path: Path) -> list[dict]:
    if not summary_path.exists():
        return []

    summary_df = pd.read_csv(summary_path)
    summaries = []
    for _, row in summary_df.iterrows():
        summaries.append(
            {
                "clusterId": int(row["cluster_id"]),
                "nodeCount": int(row["node_count"]),
                "edgeCount": int(row["edge_count"]),
                "topLabels": parse_top_labels(row.get("top_labels", ""))[:5],
            }
        )
    return summaries


def main() -> None:
    args = parse_args()

    run_dir = resolve_path(args.run_dir)
    bundle_json = resolve_path(args.bundle_json)
    cluster_summary = resolve_path(args.cluster_summary)
    output_path = resolve_path(args.output)
    node_csv = run_dir / "graph" / "symptom_node_list.csv"
    edge_csv = run_dir / "graph" / "symptom_edge_list.csv"

    if not node_csv.exists():
        raise FileNotFoundError(f"Missing node CSV: {node_csv}")
    if not edge_csv.exists():
        raise FileNotFoundError(f"Missing edge CSV: {edge_csv}")

    node_df = pd.read_csv(node_csv)
    edge_df = pd.read_csv(edge_csv)
    bundle_map = load_bundle_map(bundle_json)

    payload = {
        "metadata": {
            "runName": run_dir.name,
            "nodeCount": int(len(node_df)),
            "edgeCount": int(len(edge_df)),
            "sourceNodeCsv": str(node_csv.relative_to(PROJECT_ROOT)),
            "sourceEdgeCsv": str(edge_csv.relative_to(PROJECT_ROOT)),
            "sourceBundleJson": (
                str(bundle_json.relative_to(PROJECT_ROOT))
                if bundle_json.exists()
                else None
            ),
            "sourceClusterSummary": (
                str(cluster_summary.relative_to(PROJECT_ROOT))
                if cluster_summary.exists()
                else None
            ),
            "clusters": load_cluster_summaries(cluster_summary),
        },
        "nodes": [
            {
                "id": row["cui"],
                "label": row["label"],
                "noteFrequency": int(row["note_frequency"]),
                "weightedDegree": int(row["weighted_degree"]),
                "clusterId": (
                    int(bundle_map[row["cui"]]["cluster_id"])
                    if row["cui"] in bundle_map and pd.notna(bundle_map[row["cui"]].get("cluster_id"))
                    else None
                ),
                "clusterSize": (
                    int(bundle_map[row["cui"]]["cluster_size"])
                    if row["cui"] in bundle_map and pd.notna(bundle_map[row["cui"]].get("cluster_size"))
                    else None
                ),
                "bridgeStrength": (
                    float(bundle_map[row["cui"]]["bridge_strength"])
                    if row["cui"] in bundle_map and pd.notna(bundle_map[row["cui"]].get("bridge_strength"))
                    else None
                ),
                "bridgeRatio": (
                    float(bundle_map[row["cui"]]["bridge_ratio"])
                    if row["cui"] in bundle_map and pd.notna(bundle_map[row["cui"]].get("bridge_ratio"))
                    else None
                ),
                "bridgeEdgeCount": (
                    int(bundle_map[row["cui"]]["bridge_edge_count"])
                    if row["cui"] in bundle_map and pd.notna(bundle_map[row["cui"]].get("bridge_edge_count"))
                    else None
                ),
                "bridgeNeighborClusterCount": (
                    int(bundle_map[row["cui"]]["bridge_neighbor_cluster_count"])
                    if row["cui"] in bundle_map and pd.notna(bundle_map[row["cui"]].get("bridge_neighbor_cluster_count"))
                    else None
                ),
                "bridgeNeighborClusters": (
                    bundle_map[row["cui"]].get("bridge_neighbor_clusters", "[]")
                    if row["cui"] in bundle_map
                    else "[]"
                ),
                "topGraphNeighbors": (
                    normalize_graph_neighbors(bundle_map[row["cui"]].get("top_graph_neighbors"))
                    if row["cui"] in bundle_map
                    else []
                ),
                "topEmbeddingNeighbors": (
                    normalize_embedding_neighbors(
                        bundle_map[row["cui"]].get("top_embedding_neighbors")
                    )
                    if row["cui"] in bundle_map
                    else []
                ),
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
