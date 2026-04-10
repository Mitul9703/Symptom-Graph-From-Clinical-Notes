import ast
import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.vocabulary.curated_filter import filter_grouped_symptom_df


DATA_PATH = Path("results/symptoms_extract.csv")
OUTPUT_DIR = Path("results/graph")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def load_extracted_symptoms(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        raise FileNotFoundError(f"Could not find file: {csv_path}")
    return pd.read_csv(csv_path)


def parse_list_column(value):
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if pd.isna(value):
        return []
    return ast.literal_eval(value)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a symptom co-occurrence graph from note-level extraction output."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DATA_PATH,
        help="Path to the grouped note-level extraction CSV.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Directory for graph outputs.",
    )
    parser.add_argument(
        "--min-node-frequency",
        type=int,
        default=1,
        help="Minimum number of notes a concept must appear in to remain in the graph.",
    )
    parser.add_argument(
        "--min-edge-weight",
        type=int,
        default=1,
        help="Minimum co-occurrence count for an edge to remain in the graph.",
    )
    parser.add_argument(
        "--max-visualize-nodes",
        type=int,
        default=30,
        help="Maximum number of top nodes to include in the PNG visualization.",
    )
    parser.add_argument(
        "--skip-visualization",
        action="store_true",
        help="Skip PNG graph rendering and only write CSV outputs.",
    )
    return parser.parse_args()


def clean_note_symptoms(df: pd.DataFrame) -> pd.DataFrame:
    df = filter_grouped_symptom_df(df)

    # Parse stringified lists into real Python lists
    df["symptoms"] = df["symptoms"].apply(parse_list_column)
    df["cui"] = df["cui"].apply(parse_list_column)
    df["concept_pairs"] = df.apply(build_concept_pairs_for_note, axis=1)
    df["concept_pairs"] = df["concept_pairs"].apply(lambda pairs: sorted(pairs, key=lambda x: x[1]))
    df["symptoms"] = df["concept_pairs"].apply(lambda pairs: [label for _, label in pairs])
    df["cui"] = df["concept_pairs"].apply(lambda pairs: [cui for cui, _ in pairs])

    # Keep only notes with at least 2 unique CUIs
    df = df[df["concept_pairs"].apply(len) >= 2].copy()

    return df


def build_concept_pairs_for_note(row: pd.Series) -> list[tuple[str, str]]:
    pairs = []
    seen_cuis = set()

    for label, cui in zip(row["symptoms"], row["cui"]):
        if not cui or cui in seen_cuis:
            continue
        seen_cuis.add(cui)
        pairs.append((cui, label))

    return pairs


def generate_cui_pairs(cui_list: list[str]) -> list[tuple[str, str]]:
    return list(combinations(cui_list, 2))


def build_edge_counter(df: pd.DataFrame) -> Counter:
    pair_counter = Counter()

    for cui_list in df["cui"]:
        pairs = generate_cui_pairs(cui_list)
        pair_counter.update(pairs)

    return pair_counter


def edge_counter_to_dataframe(pair_counter: Counter, label_map: dict[str, str]) -> pd.DataFrame:
    edge_df = pd.DataFrame(
        [(src, tgt, wt) for (src, tgt), wt in pair_counter.items()],
        columns=["source_cui", "target_cui", "weight"]
    )
    if edge_df.empty:
        return edge_df

    edge_df["source_label"] = edge_df["source_cui"].map(label_map)
    edge_df["target_label"] = edge_df["target_cui"].map(label_map)
    return edge_df.sort_values("weight", ascending=False).reset_index(drop=True)


def add_edge_metrics(
    edge_df: pd.DataFrame,
    node_frequency: Counter,
    total_notes: int,
) -> pd.DataFrame:
    if edge_df.empty:
        return edge_df

    metric_df = edge_df.copy()
    metric_df["source_note_frequency"] = metric_df["source_cui"].map(node_frequency)
    metric_df["target_note_frequency"] = metric_df["target_cui"].map(node_frequency)

    union = (
        metric_df["source_note_frequency"]
        + metric_df["target_note_frequency"]
        - metric_df["weight"]
    )
    metric_df["jaccard"] = metric_df["weight"] / union
    metric_df["lift"] = (
        metric_df["weight"] * total_notes
    ) / (
        metric_df["source_note_frequency"] * metric_df["target_note_frequency"]
    )

    return metric_df.sort_values("weight", ascending=False).reset_index(drop=True)


def build_networkx_graph(edge_df: pd.DataFrame) -> nx.Graph:
    G = nx.Graph()

    for _, row in edge_df.iterrows():
        G.add_edge(
            row["source_cui"],
            row["target_cui"],
            weight=row["weight"],
        )

    return G


def build_label_map(df: pd.DataFrame) -> dict[str, str]:
    label_map = {}
    for pairs in df["concept_pairs"]:
        for cui, label in pairs:
            label_map.setdefault(cui, label)
    return label_map


def build_node_frequency(df: pd.DataFrame) -> Counter:
    node_counter = Counter()
    for cui_list in df["cui"]:
        node_counter.update(cui_list)
    return node_counter


def filter_notes_by_node_frequency(df: pd.DataFrame, node_frequency: Counter, min_node_frequency: int) -> pd.DataFrame:
    filtered_df = df.copy()
    filtered_df["concept_pairs"] = filtered_df["concept_pairs"].apply(
        lambda pairs: [(cui, label) for cui, label in pairs if node_frequency[cui] >= min_node_frequency]
    )
    filtered_df["symptoms"] = filtered_df["concept_pairs"].apply(lambda pairs: [label for _, label in pairs])
    filtered_df["cui"] = filtered_df["concept_pairs"].apply(lambda pairs: [cui for cui, _ in pairs])
    filtered_df = filtered_df[filtered_df["concept_pairs"].apply(len) >= 2].copy()
    return filtered_df


def filter_edge_dataframe(edge_df: pd.DataFrame, min_edge_weight: int) -> pd.DataFrame:
    if edge_df.empty or min_edge_weight <= 1:
        return edge_df
    return edge_df[edge_df["weight"] >= min_edge_weight].copy().reset_index(drop=True)


def print_graph_stats(G: nx.Graph, label_map: dict[str, str]) -> None:
    print("=" * 60)
    print("GRAPH STATISTICS")
    print("=" * 60)
    print(f"Number of nodes: {G.number_of_nodes()}")
    print(f"Number of edges: {G.number_of_edges()}")

    degrees = dict(G.degree())
    weighted_degrees = dict(G.degree(weight="weight"))

    top_degree = sorted(degrees.items(), key=lambda x: x[1], reverse=True)[:10]
    top_weighted_degree = sorted(weighted_degrees.items(), key=lambda x: x[1], reverse=True)[:10]

    print("\nTop 10 nodes by degree:")
    for cui, degree in top_degree:
        print(f"  {label_map.get(cui, cui)} ({cui}): {degree}")

    print("\nTop 10 nodes by weighted degree:")
    for cui, degree in top_weighted_degree:
        print(f"  {label_map.get(cui, cui)} ({cui}): {degree}")


def visualize_graph(
    G: nx.Graph,
    label_map: dict[str, str],
    output_path: Path,
    max_nodes: int = 30,
) -> None:
    """
    Visualize a smaller subgraph of top nodes by weighted degree.
    """
    if G.number_of_nodes() == 0:
        print("Graph is empty. Skipping visualization.")
        return

    weighted_degrees = dict(G.degree(weight="weight"))
    top_nodes = sorted(weighted_degrees, key=weighted_degrees.get, reverse=True)[:max_nodes]
    subG = G.subgraph(top_nodes).copy()

    plt.figure(figsize=(14, 10))
    pos = nx.spring_layout(subG, seed=42)

    edge_widths = [subG[u][v]["weight"] for u, v in subG.edges()]
    edge_widths = [max(1, w / 2) for w in edge_widths]

    nx.draw_networkx_nodes(subG, pos, node_size=1800)
    subgraph_labels = {node: label_map.get(node, node) for node in subG.nodes()}
    nx.draw_networkx_labels(subG, pos, labels=subgraph_labels, font_size=9)
    nx.draw_networkx_edges(subG, pos, width=edge_widths)

    edge_labels = {(u, v): subG[u][v]["weight"] for u, v in subG.edges()}
    nx.draw_networkx_edge_labels(subG, pos, edge_labels=edge_labels, font_size=8)

    plt.title(f"Symptom Co-occurrence Graph (Top {len(top_nodes)} Nodes)")
    plt.axis("off")
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()

    print(f"Saved graph visualization to: {output_path}")


def save_node_list(
    G: nx.Graph,
    label_map: dict[str, str],
    node_frequency: Counter,
    output_path: Path,
) -> None:
    weighted_degrees = dict(G.degree(weight="weight"))
    node_df = pd.DataFrame(
        [
            {
                "cui": node,
                "label": label_map.get(node, node),
                "note_frequency": node_frequency[node],
                "weighted_degree": weighted_degrees[node],
            }
            for node in G.nodes()
        ]
    ).sort_values(["weighted_degree", "note_frequency"], ascending=False)

    node_df.to_csv(output_path, index=False)
    print(f"Saved node list to: {output_path}")


def main():
    args = parse_args()

    input_path = args.input
    if not input_path.is_absolute():
        input_path = Path.cwd() / input_path

    output_dir = args.output_dir
    if not output_dir.is_absolute():
        output_dir = Path.cwd() / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading extracted symptom data...")
    df = load_extracted_symptoms(input_path)

    required_cols = {"note_id", "subject_id", "symptoms", "cui"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    print("Cleaning note-level symptom lists...")
    df = clean_note_symptoms(df)
    label_map = build_label_map(df)
    node_frequency = build_node_frequency(df)
    total_notes = len(df)

    if args.min_node_frequency > 1:
        print(f"Applying minimum node frequency filter: {args.min_node_frequency}")
        df = filter_notes_by_node_frequency(df, node_frequency, args.min_node_frequency)
        label_map = build_label_map(df)
        node_frequency = build_node_frequency(df)
        total_notes = len(df)

    print(f"Usable notes after cleaning: {len(df)}")

    print("Building co-occurrence counts...")
    pair_counter = build_edge_counter(df)

    edge_df = edge_counter_to_dataframe(pair_counter, label_map)
    edge_df = filter_edge_dataframe(edge_df, args.min_edge_weight)
    edge_df = add_edge_metrics(edge_df, node_frequency, total_notes)
    edge_csv_path = output_dir / "symptom_edge_list.csv"
    edge_df.to_csv(edge_csv_path, index=False)
    print(f"Saved edge list to: {edge_csv_path}")

    print("Building NetworkX graph...")
    G = build_networkx_graph(edge_df)

    print_graph_stats(G, label_map)

    filtered_node_frequency = Counter()
    for node in G.nodes():
        filtered_node_frequency[node] = node_frequency[node]

    node_csv_path = output_dir / "symptom_node_list.csv"
    save_node_list(G, label_map, filtered_node_frequency, node_csv_path)

    if args.skip_visualization:
        print("Skipping graph visualization.")
    else:
        graph_img_path = output_dir / "symptom_graph_top_nodes.png"
        visualize_graph(G, label_map, graph_img_path, max_nodes=args.max_visualize_nodes)


if __name__ == "__main__":
    main()
