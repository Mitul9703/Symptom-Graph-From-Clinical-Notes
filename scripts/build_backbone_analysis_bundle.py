"""
Build a consolidated per-symptom analysis bundle from the current best backbone graph outputs.

The bundle merges:
- shared node metadata
- backbone community assignments
- bridge metrics
- top graph neighbors by jaccard
- top embedding neighbors

Outputs:
- symptom_analysis_bundle.csv
- symptom_analysis_bundle.json
- bundle_metadata.json

Default inputs are wired to the current best baseline:
- cleaned 44k graph
- backbone Louvain communities at alpha=0.2
- bridge metrics on that backbone
- baseline embedding neighbors on that backbone
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_NODE_INPUT = (
    PROJECT_ROOT
    / "results"
    / "final_symptom_graph_44k_processed_notes"
    / "graph"
    / "symptom_node_list.csv"
)
DEFAULT_EDGE_INPUT = (
    PROJECT_ROOT
    / "community_detection"
    / "runs"
    / "backbone_louvain_jaccard_edge2_alpha0p2"
    / "backbone_edge_list.csv"
)
DEFAULT_CLUSTER_INPUT = (
    PROJECT_ROOT
    / "community_detection"
    / "runs"
    / "backbone_louvain_jaccard_edge2_alpha0p2"
    / "node_cluster_assignments.csv"
)
DEFAULT_BRIDGE_INPUT = (
    PROJECT_ROOT
    / "community_detection"
    / "bridge_runs"
    / "bridge_backbone_alpha0p2"
    / "node_bridge_metrics.csv"
)
DEFAULT_EMBED_NEIGHBOR_INPUT = (
    PROJECT_ROOT
    / "node_embeddings"
    / "runs"
    / "backbone_alpha0p2_embeddings"
    / "nearest_neighbors.csv"
)
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "results" / "backbone_analysis_bundle"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a consolidated backbone symptom analysis bundle."
    )
    parser.add_argument("--node-input", type=Path, default=DEFAULT_NODE_INPUT)
    parser.add_argument("--edge-input", type=Path, default=DEFAULT_EDGE_INPUT)
    parser.add_argument("--cluster-input", type=Path, default=DEFAULT_CLUSTER_INPUT)
    parser.add_argument("--bridge-input", type=Path, default=DEFAULT_BRIDGE_INPUT)
    parser.add_argument("--embed-neighbor-input", type=Path, default=DEFAULT_EMBED_NEIGHBOR_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--top-k-neighbors",
        type=int,
        default=5,
        help="Number of graph and embedding neighbors to store per symptom.",
    )
    return parser.parse_args()


def resolve_path(path: Path) -> Path:
    return path if path.is_absolute() else PROJECT_ROOT / path


def build_top_graph_neighbors(edge_df: pd.DataFrame, top_k: int) -> dict[str, list[dict]]:
    neighbor_map: dict[str, list[dict]] = {}

    per_node_rows: dict[str, list[dict]] = {}
    for row in edge_df.itertuples(index=False):
        source = str(row.source_cui)
        target = str(row.target_cui)

        source_entry = {
            "neighbor_cui": target,
            "neighbor_label": row.target_label,
            "weight": float(row.weight),
            "jaccard": float(row.jaccard),
            "lift": float(row.lift),
        }
        target_entry = {
            "neighbor_cui": source,
            "neighbor_label": row.source_label,
            "weight": float(row.weight),
            "jaccard": float(row.jaccard),
            "lift": float(row.lift),
        }
        per_node_rows.setdefault(source, []).append(source_entry)
        per_node_rows.setdefault(target, []).append(target_entry)

    for cui, rows in per_node_rows.items():
        ranked = sorted(rows, key=lambda item: (item["jaccard"], item["weight"]), reverse=True)
        neighbor_map[cui] = ranked[:top_k]

    return neighbor_map


def build_top_embedding_neighbors(nearest_df: pd.DataFrame, top_k: int) -> dict[str, list[dict]]:
    neighbor_map: dict[str, list[dict]] = {}
    for source_cui, sub in nearest_df.groupby("source_cui", dropna=False):
        ranked = sub.sort_values(["rank", "cosine_similarity"], ascending=[True, False]).head(top_k)
        neighbor_map[str(source_cui)] = [
            {
                "neighbor_cui": str(row.target_cui),
                "neighbor_label": row.target_label,
                "cosine_similarity": float(row.cosine_similarity),
            }
            for row in ranked.itertuples(index=False)
        ]
    return neighbor_map


def main() -> None:
    args = parse_args()

    node_input = resolve_path(args.node_input)
    edge_input = resolve_path(args.edge_input)
    cluster_input = resolve_path(args.cluster_input)
    bridge_input = resolve_path(args.bridge_input)
    embed_neighbor_input = resolve_path(args.embed_neighbor_input)
    output_dir = resolve_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    node_df = pd.read_csv(node_input)
    edge_df = pd.read_csv(edge_input)
    cluster_df = pd.read_csv(cluster_input)
    bridge_df = pd.read_csv(bridge_input)
    nearest_df = pd.read_csv(embed_neighbor_input)

    graph_neighbor_map = build_top_graph_neighbors(edge_df, args.top_k_neighbors)
    embed_neighbor_map = build_top_embedding_neighbors(nearest_df, args.top_k_neighbors)

    bundle_df = node_df.merge(
        cluster_df[
            ["cui", "cluster_id", "cluster_size", "degree", "cluster_internal_weighted_degree"]
        ],
        on="cui",
        how="left",
    ).merge(
        bridge_df[
            [
                "cui",
                "bridge_strength",
                "internal_strength",
                "bridge_ratio",
                "bridge_raw_weight_sum",
                "internal_raw_weight_sum",
                "bridge_edge_count",
                "internal_edge_count",
                "bridge_neighbor_cluster_count",
                "bridge_neighbor_clusters",
            ]
        ],
        on="cui",
        how="left",
    )

    bundle_df["top_graph_neighbors"] = bundle_df["cui"].astype(str).map(graph_neighbor_map)
    bundle_df["top_embedding_neighbors"] = bundle_df["cui"].astype(str).map(embed_neighbor_map)

    bundle_df = bundle_df.sort_values(
        ["weighted_degree", "note_frequency"],
        ascending=[False, False],
    ).reset_index(drop=True)

    csv_path = output_dir / "symptom_analysis_bundle.csv"
    json_path = output_dir / "symptom_analysis_bundle.json"
    metadata_path = output_dir / "bundle_metadata.json"

    bundle_df.to_csv(csv_path, index=False)
    json_path.write_text(
        bundle_df.to_json(orient="records", indent=2),
        encoding="utf-8",
    )
    metadata = {
        "node_input": str(node_input),
        "edge_input": str(edge_input),
        "cluster_input": str(cluster_input),
        "bridge_input": str(bridge_input),
        "embed_neighbor_input": str(embed_neighbor_input),
        "row_count": int(len(bundle_df)),
        "top_k_neighbors": int(args.top_k_neighbors),
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print("=" * 80)
    print("BACKBONE ANALYSIS BUNDLE")
    print("=" * 80)
    print(f"Rows: {len(bundle_df)}")
    print(f"Output directory: {output_dir}")
    print()
    print(bundle_df.head(15).to_string(index=False))
    print()
    print(f"Saved CSV bundle to: {csv_path}")
    print(f"Saved JSON bundle to: {json_path}")
    print(f"Saved metadata to: {metadata_path}")


if __name__ == "__main__":
    main()
