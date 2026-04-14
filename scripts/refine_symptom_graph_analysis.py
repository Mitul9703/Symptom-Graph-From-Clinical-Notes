from __future__ import annotations

import argparse
import json
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from networkx.algorithms.community import louvain_communities, modularity


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_NODE_INPUT = (
    PROJECT_ROOT
    / "results"
    / "final_symptom_graph_129200_processed_notes"
    / "graph"
    / "symptom_node_list.csv"
)
DEFAULT_EDGE_INPUT = (
    PROJECT_ROOT
    / "results"
    / "final_symptom_graph_129200_processed_notes"
    / "graph"
    / "symptom_edge_list.csv"
)
DEFAULT_OUTPUT_DIR = (
    PROJECT_ROOT / "results" / "final_symptom_graph_129200_refined_analysis"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a refined analysis stack for a symptom graph."
    )
    parser.add_argument("--node-input", type=Path, default=DEFAULT_NODE_INPUT)
    parser.add_argument("--edge-input", type=Path, default=DEFAULT_EDGE_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--backbone-weight-column",
        type=str,
        default="jaccard",
        choices=["jaccard", "lift", "weight"],
    )
    parser.add_argument(
        "--cluster-weight-column",
        type=str,
        default="jaccard",
        choices=["jaccard", "lift", "weight"],
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=0.2,
        help="Disparity-filter alpha threshold. Lower is stricter.",
    )
    parser.add_argument(
        "--resolution",
        type=float,
        default=1.0,
        help="Louvain resolution parameter.",
    )
    parser.add_argument(
        "--embedding-dim",
        type=int,
        default=16,
        help="Dimension for the spectral embedding used to compute neighbors.",
    )
    parser.add_argument(
        "--neighbor-top-k",
        type=int,
        default=5,
        help="How many graph and embedding neighbors to store per symptom.",
    )
    return parser.parse_args()


def resolve_path(path: Path) -> Path:
    return path if path.is_absolute() else PROJECT_ROOT / path


def disparity_keep_mask(edge_df: pd.DataFrame, weight_column: str, alpha: float) -> pd.Series:
    adjacency: dict[str, list[tuple[int, float]]] = {}
    strength: dict[str, float] = {}

    for idx, row in edge_df.iterrows():
        src = str(row["source_cui"])
        tgt = str(row["target_cui"])
        w = float(row[weight_column])
        adjacency.setdefault(src, []).append((idx, w))
        adjacency.setdefault(tgt, []).append((idx, w))
        strength[src] = strength.get(src, 0.0) + w
        strength[tgt] = strength.get(tgt, 0.0) + w

    keep = np.zeros(len(edge_df), dtype=bool)

    for node, neighbors in adjacency.items():
        degree = len(neighbors)
        if degree <= 1:
            for idx, _ in neighbors:
                keep[idx] = True
            continue

        node_strength = strength[node]
        if node_strength <= 0:
            continue

        for idx, w in neighbors:
            p_ij = w / node_strength
            alpha_ij = (1.0 - p_ij) ** (degree - 1)
            if alpha_ij < alpha:
                keep[idx] = True

    return pd.Series(keep, index=edge_df.index)


def build_graph(edge_df: pd.DataFrame, weight_column: str) -> nx.Graph:
    graph = nx.Graph()
    for row in edge_df.itertuples(index=False):
        src = str(row.source_cui)
        tgt = str(row.target_cui)
        graph.add_edge(
            src,
            tgt,
            weight=float(getattr(row, weight_column)),
            raw_weight=float(row.weight),
            jaccard=float(row.jaccard),
            lift=float(row.lift),
            source_label=row.source_label,
            target_label=row.target_label,
        )
    return graph


def build_cluster_outputs(
    graph: nx.Graph,
    node_df: pd.DataFrame,
    edge_df: pd.DataFrame,
    resolution: float,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int], dict]:
    communities = louvain_communities(
        graph,
        weight="weight",
        resolution=resolution,
        seed=42,
    )
    communities = sorted(communities, key=len, reverse=True)
    cluster_map: dict[str, int] = {}
    cluster_size_map: dict[int, int] = {}
    for idx, community in enumerate(communities):
        cluster_size_map[idx] = len(community)
        for cui in community:
            cluster_map[cui] = idx

    internal_weight: dict[str, float] = {cui: 0.0 for cui in graph.nodes}
    for src, tgt, data in graph.edges(data=True):
        if cluster_map[src] == cluster_map[tgt]:
            internal_weight[src] += float(data["weight"])
            internal_weight[tgt] += float(data["weight"])

    degree_map = dict(graph.degree())
    cluster_df = node_df.copy()
    cluster_df = cluster_df[cluster_df["cui"].astype(str).isin(cluster_map)].copy()
    cluster_df["cui"] = cluster_df["cui"].astype(str)
    cluster_df["cluster_id"] = cluster_df["cui"].map(cluster_map)
    cluster_df["cluster_size"] = cluster_df["cluster_id"].map(cluster_size_map)
    cluster_df["degree"] = cluster_df["cui"].map(degree_map).fillna(0).astype(int)
    cluster_df["cluster_internal_weighted_degree"] = (
        cluster_df["cui"].map(internal_weight).fillna(0.0)
    )
    cluster_df = cluster_df[
        [
            "cui",
            "label",
            "note_frequency",
            "weighted_degree",
            "cluster_id",
            "cluster_size",
            "degree",
            "cluster_internal_weighted_degree",
        ]
    ].sort_values(
        ["cluster_id", "note_frequency", "weighted_degree"],
        ascending=[True, False, False],
    )

    label_lookup = (
        node_df.assign(cui=node_df["cui"].astype(str))
        .set_index("cui")["label"]
        .to_dict()
    )

    cluster_summary_rows = []
    for cluster_id, community in enumerate(communities):
        sub = cluster_df[cluster_df["cluster_id"] == cluster_id].sort_values(
            ["note_frequency", "weighted_degree"],
            ascending=[False, False],
        )
        cluster_edges = edge_df[
            edge_df["source_cui"].astype(str).isin(community)
            & edge_df["target_cui"].astype(str).isin(community)
        ]
        top_labels = sub["label"].head(10).tolist()
        cluster_summary_rows.append(
            {
                "cluster_id": cluster_id,
                "cluster_size": len(community),
                "internal_edge_count": int(len(cluster_edges)),
                "internal_raw_weight_sum": float(cluster_edges["weight"].sum()),
                "internal_jaccard_sum": float(cluster_edges["jaccard"].sum()),
                "top_labels": " | ".join(top_labels),
            }
        )

    cluster_summary_df = pd.DataFrame(cluster_summary_rows).sort_values(
        ["cluster_size", "internal_raw_weight_sum"],
        ascending=[False, False],
    )

    inter_rows = []
    for row in edge_df.itertuples(index=False):
        src = str(row.source_cui)
        tgt = str(row.target_cui)
        src_cluster = cluster_map.get(src)
        tgt_cluster = cluster_map.get(tgt)
        if src_cluster is None or tgt_cluster is None or src_cluster == tgt_cluster:
            continue
        low, high = sorted((src_cluster, tgt_cluster))
        inter_rows.append(
            {
                "source_cluster_id": low,
                "target_cluster_id": high,
                "edge_weight": float(row.weight),
                "edge_jaccard": float(row.jaccard),
            }
        )
    inter_df = pd.DataFrame(inter_rows)
    if not inter_df.empty:
        inter_df = (
            inter_df.groupby(["source_cluster_id", "target_cluster_id"], as_index=False)
            .agg(
                inter_edge_count=("edge_weight", "size"),
                inter_raw_weight_sum=("edge_weight", "sum"),
                inter_jaccard_sum=("edge_jaccard", "sum"),
            )
            .sort_values(["inter_raw_weight_sum", "inter_edge_count"], ascending=[False, False])
        )

    mod = modularity(graph, communities, weight="weight") if graph.number_of_edges() else 0.0
    metadata = {
        "community_count": len(communities),
        "largest_cluster_size": max((len(c) for c in communities), default=0),
        "modularity": float(mod),
        "resolution": float(resolution),
    }
    return cluster_df, cluster_summary_df, cluster_map, metadata, inter_df


def build_bridge_metrics(
    graph: nx.Graph,
    cluster_map: dict[str, int],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    for node in graph.nodes:
        node_cluster = cluster_map[node]
        bridge_strength = 0.0
        internal_strength = 0.0
        bridge_raw_weight_sum = 0.0
        internal_raw_weight_sum = 0.0
        bridge_edge_count = 0
        internal_edge_count = 0
        neighbor_clusters: set[int] = set()

        for neighbor, data in graph[node].items():
            same_cluster = cluster_map[neighbor] == node_cluster
            weight = float(data["weight"])
            raw_weight = float(data["raw_weight"])
            if same_cluster:
                internal_strength += weight
                internal_raw_weight_sum += raw_weight
                internal_edge_count += 1
            else:
                bridge_strength += weight
                bridge_raw_weight_sum += raw_weight
                bridge_edge_count += 1
                neighbor_clusters.add(cluster_map[neighbor])

        total_strength = bridge_strength + internal_strength
        rows.append(
            {
                "cui": node,
                "bridge_strength": bridge_strength,
                "internal_strength": internal_strength,
                "bridge_ratio": (bridge_strength / total_strength) if total_strength else 0.0,
                "bridge_raw_weight_sum": bridge_raw_weight_sum,
                "internal_raw_weight_sum": internal_raw_weight_sum,
                "bridge_edge_count": bridge_edge_count,
                "internal_edge_count": internal_edge_count,
                "bridge_neighbor_cluster_count": len(neighbor_clusters),
                "bridge_neighbor_clusters": "|".join(map(str, sorted(neighbor_clusters))),
            }
        )

    bridge_df = pd.DataFrame(rows).sort_values(
        ["bridge_strength", "bridge_neighbor_cluster_count", "bridge_ratio"],
        ascending=[False, False, False],
    )

    community_summary = (
        bridge_df.assign(cluster_id=bridge_df["cui"].map(cluster_map))
        .groupby("cluster_id", as_index=False)
        .agg(
            cluster_size=("cui", "size"),
            mean_bridge_strength=("bridge_strength", "mean"),
            mean_bridge_ratio=("bridge_ratio", "mean"),
            total_bridge_raw_weight=("bridge_raw_weight_sum", "sum"),
        )
        .sort_values(["mean_bridge_strength", "total_bridge_raw_weight"], ascending=[False, False])
    )
    return bridge_df, community_summary


def build_graph_neighbor_map(edge_df: pd.DataFrame, top_k: int) -> dict[str, list[dict]]:
    neighbor_map: dict[str, list[dict]] = {}
    per_node_rows: dict[str, list[dict]] = {}

    for row in edge_df.itertuples(index=False):
        src = str(row.source_cui)
        tgt = str(row.target_cui)
        src_entry = {
            "neighbor_cui": tgt,
            "neighbor_label": row.target_label,
            "weight": float(row.weight),
            "jaccard": float(row.jaccard),
            "lift": float(row.lift),
        }
        tgt_entry = {
            "neighbor_cui": src,
            "neighbor_label": row.source_label,
            "weight": float(row.weight),
            "jaccard": float(row.jaccard),
            "lift": float(row.lift),
        }
        per_node_rows.setdefault(src, []).append(src_entry)
        per_node_rows.setdefault(tgt, []).append(tgt_entry)

    for cui, rows in per_node_rows.items():
        ranked = sorted(rows, key=lambda item: (item["jaccard"], item["weight"]), reverse=True)
        neighbor_map[cui] = ranked[:top_k]
    return neighbor_map


def build_spectral_neighbors(
    node_df: pd.DataFrame,
    edge_df: pd.DataFrame,
    dim: int,
    top_k: int,
) -> tuple[pd.DataFrame, dict[str, list[dict]], dict]:
    ordered = node_df["cui"].astype(str).tolist()
    idx = {cui: i for i, cui in enumerate(ordered)}
    adjacency = np.zeros((len(ordered), len(ordered)), dtype=float)

    for row in edge_df.itertuples(index=False):
        src = idx[str(row.source_cui)]
        tgt = idx[str(row.target_cui)]
        weight = float(row.jaccard)
        adjacency[src, tgt] = weight
        adjacency[tgt, src] = weight

    rank = min(max(2, dim), max(2, len(ordered) - 1))
    u, s, _ = np.linalg.svd(adjacency, full_matrices=False)
    emb = u[:, :rank] * np.sqrt(s[:rank])
    norms = np.linalg.norm(emb, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    emb = emb / norms
    cosine = emb @ emb.T

    label_map = node_df.assign(cui=node_df["cui"].astype(str)).set_index("cui")["label"].to_dict()
    rows = []
    neighbor_map: dict[str, list[dict]] = {}
    for i, cui in enumerate(ordered):
        scores = cosine[i].copy()
        scores[i] = -1.0
        top_idx = np.argsort(scores)[::-1][:top_k]
        neighbors = []
        for rank_idx, j in enumerate(top_idx, start=1):
            neighbor_cui = ordered[j]
            sim = float(scores[j])
            neighbors.append(
                {
                    "neighbor_cui": neighbor_cui,
                    "neighbor_label": label_map.get(neighbor_cui, neighbor_cui),
                    "cosine_similarity": sim,
                }
            )
            rows.append(
                {
                    "source_cui": cui,
                    "source_label": label_map.get(cui, cui),
                    "target_cui": neighbor_cui,
                    "target_label": label_map.get(neighbor_cui, neighbor_cui),
                    "rank": rank_idx,
                    "cosine_similarity": sim,
                }
            )
        neighbor_map[cui] = neighbors

    metadata = {
        "embedding_dim": rank,
        "neighbor_top_k": top_k,
        "method": "spectral_svd_on_backbone_jaccard",
    }
    return pd.DataFrame(rows), neighbor_map, metadata


def build_bundle(
    node_df: pd.DataFrame,
    cluster_df: pd.DataFrame,
    bridge_df: pd.DataFrame,
    graph_neighbor_map: dict[str, list[dict]],
    embed_neighbor_map: dict[str, list[dict]],
) -> pd.DataFrame:
    bundle_df = node_df.copy()
    bundle_df["cui"] = bundle_df["cui"].astype(str)
    bundle_df = bundle_df.merge(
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
    bundle_df["top_graph_neighbors"] = bundle_df["cui"].map(graph_neighbor_map)
    bundle_df["top_embedding_neighbors"] = bundle_df["cui"].map(embed_neighbor_map)
    bundle_df = bundle_df.sort_values(
        ["weighted_degree", "note_frequency"],
        ascending=[False, False],
    ).reset_index(drop=True)
    return bundle_df


def main() -> None:
    args = parse_args()

    node_input = resolve_path(args.node_input)
    edge_input = resolve_path(args.edge_input)
    output_dir = resolve_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    backbone_dir = output_dir / "backbone"
    community_dir = output_dir / "community"
    bridge_dir = output_dir / "bridge"
    embedding_dir = output_dir / "embeddings"
    bundle_dir = output_dir / "bundle"
    for path in [backbone_dir, community_dir, bridge_dir, embedding_dir, bundle_dir]:
        path.mkdir(parents=True, exist_ok=True)

    node_df = pd.read_csv(node_input)
    edge_df = pd.read_csv(edge_input)
    node_df["cui"] = node_df["cui"].astype(str)
    edge_df["source_cui"] = edge_df["source_cui"].astype(str)
    edge_df["target_cui"] = edge_df["target_cui"].astype(str)

    keep_mask = disparity_keep_mask(
        edge_df=edge_df,
        weight_column=args.backbone_weight_column,
        alpha=args.alpha,
    )
    backbone_edge_df = edge_df[keep_mask].copy().reset_index(drop=True)

    backbone_nodes = sorted(
        set(backbone_edge_df["source_cui"]).union(backbone_edge_df["target_cui"])
    )
    backbone_node_df = node_df[node_df["cui"].isin(backbone_nodes)].copy().reset_index(drop=True)

    graph = build_graph(backbone_edge_df, args.cluster_weight_column)

    cluster_df, cluster_summary_df, cluster_map, community_metadata, inter_df = build_cluster_outputs(
        graph=graph,
        node_df=backbone_node_df,
        edge_df=backbone_edge_df,
        resolution=args.resolution,
    )
    bridge_df, bridge_summary_df = build_bridge_metrics(graph=graph, cluster_map=cluster_map)
    nearest_df, embed_neighbor_map, embedding_metadata = build_spectral_neighbors(
        node_df=backbone_node_df,
        edge_df=backbone_edge_df,
        dim=args.embedding_dim,
        top_k=args.neighbor_top_k,
    )
    graph_neighbor_map = build_graph_neighbor_map(backbone_edge_df, args.neighbor_top_k)
    bundle_df = build_bundle(
        node_df=backbone_node_df,
        cluster_df=cluster_df,
        bridge_df=bridge_df,
        graph_neighbor_map=graph_neighbor_map,
        embed_neighbor_map=embed_neighbor_map,
    )

    backbone_edge_df.to_csv(backbone_dir / "backbone_edge_list.csv", index=False)
    backbone_node_df.to_csv(backbone_dir / "backbone_node_list.csv", index=False)
    (backbone_dir / "backbone_metadata.json").write_text(
        json.dumps(
            {
                "source_edge_input": str(edge_input),
                "source_node_input": str(node_input),
                "backbone_weight_column": args.backbone_weight_column,
                "cluster_weight_column": args.cluster_weight_column,
                "alpha": args.alpha,
                "retained_edges": int(len(backbone_edge_df)),
                "original_edges": int(len(edge_df)),
                "retained_nodes": int(len(backbone_node_df)),
                "original_nodes": int(len(node_df)),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    cluster_df.to_csv(community_dir / "node_cluster_assignments.csv", index=False)
    cluster_summary_df.to_csv(community_dir / "cluster_summary.csv", index=False)
    inter_df.to_csv(community_dir / "intercluster_edges.csv", index=False)
    (community_dir / "community_metadata.json").write_text(
        json.dumps(community_metadata, indent=2),
        encoding="utf-8",
    )

    bridge_df.to_csv(bridge_dir / "node_bridge_metrics.csv", index=False)
    bridge_summary_df.to_csv(bridge_dir / "community_bridge_summary.csv", index=False)
    (bridge_dir / "bridge_metadata.json").write_text(
        json.dumps(
            {
                "row_count": int(len(bridge_df)),
                "top_bridge_cuis": bridge_df["cui"].head(10).tolist(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    nearest_df.to_csv(embedding_dir / "nearest_neighbors.csv", index=False)
    (embedding_dir / "embedding_metadata.json").write_text(
        json.dumps(embedding_metadata, indent=2),
        encoding="utf-8",
    )

    bundle_df.to_csv(bundle_dir / "symptom_analysis_bundle.csv", index=False)
    (bundle_dir / "symptom_analysis_bundle.json").write_text(
        bundle_df.to_json(orient="records", indent=2),
        encoding="utf-8",
    )
    (bundle_dir / "bundle_metadata.json").write_text(
        json.dumps(
            {
                "row_count": int(len(bundle_df)),
                "top_k_neighbors": int(args.neighbor_top_k),
                "backbone_dir": str(backbone_dir),
                "community_dir": str(community_dir),
                "bridge_dir": str(bridge_dir),
                "embedding_dir": str(embedding_dir),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("=" * 80)
    print("REFINED SYMPTOM GRAPH ANALYSIS")
    print("=" * 80)
    print(f"Output directory: {output_dir}")
    print(f"Backbone retained edges: {len(backbone_edge_df)} / {len(edge_df)}")
    print(f"Backbone retained nodes: {len(backbone_node_df)} / {len(node_df)}")
    print(f"Community count: {community_metadata['community_count']}")
    print(f"Modularity: {community_metadata['modularity']:.4f}")
    print()
    print("Top bridge symptoms:")
    print(
        bundle_df[
            ["label", "cui", "cluster_id", "bridge_strength", "bridge_neighbor_cluster_count"]
        ]
        .sort_values(
            ["bridge_strength", "bridge_neighbor_cluster_count"],
            ascending=[False, False],
        )
        .head(15)
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
