import ast
from collections import Counter
from itertools import combinations
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd


DATA_PATH = Path("results/symptoms_extract.csv")
OUTPUT_DIR = Path("results/graph")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def load_extracted_symptoms(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        raise FileNotFoundError(f"Could not find file: {csv_path}")
    return pd.read_csv(csv_path)


def parse_list_column(value):
    if pd.isna(value):
        return []
    if isinstance(value, list):
        return value
    return ast.literal_eval(value)


def clean_note_symptoms(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # Parse stringified lists into real Python lists
    df["symptoms"] = df["symptoms"].apply(parse_list_column)
    df["cui"] = df["cui"].apply(parse_list_column)

    # Deduplicate symptom names within each note
    df["symptoms"] = df["symptoms"].apply(lambda x: sorted(set(x)))

    # Keep only notes with at least 2 symptoms
    df = df[df["symptoms"].apply(len) >= 2].copy()

    return df


def generate_symptom_pairs(symptom_list: list[str]) -> list[tuple[str, str]]:
    return list(combinations(symptom_list, 2))


def build_edge_counter(df: pd.DataFrame) -> Counter:
    pair_counter = Counter()

    for symptom_list in df["symptoms"]:
        pairs = generate_symptom_pairs(symptom_list)
        pair_counter.update(pairs)

    return pair_counter


def edge_counter_to_dataframe(pair_counter: Counter) -> pd.DataFrame:
    edge_df = pd.DataFrame(
        [(src, tgt, wt) for (src, tgt), wt in pair_counter.items()],
        columns=["source", "target", "weight"]
    )
    return edge_df.sort_values("weight", ascending=False).reset_index(drop=True)


def build_networkx_graph(edge_df: pd.DataFrame) -> nx.Graph:
    G = nx.Graph()

    for _, row in edge_df.iterrows():
        G.add_edge(row["source"], row["target"], weight=row["weight"])

    return G


def print_graph_stats(G: nx.Graph) -> None:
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
    for node, degree in top_degree:
        print(f"  {node}: {degree}")

    print("\nTop 10 nodes by weighted degree:")
    for node, degree in top_weighted_degree:
        print(f"  {node}: {degree}")


def visualize_graph(G: nx.Graph, output_path: Path, max_nodes: int = 30) -> None:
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
    nx.draw_networkx_labels(subG, pos, font_size=9)
    nx.draw_networkx_edges(subG, pos, width=edge_widths)

    edge_labels = {(u, v): subG[u][v]["weight"] for u, v in subG.edges()}
    nx.draw_networkx_edge_labels(subG, pos, edge_labels=edge_labels, font_size=8)

    plt.title(f"Symptom Co-occurrence Graph (Top {len(top_nodes)} Nodes)")
    plt.axis("off")
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()

    print(f"Saved graph visualization to: {output_path}")


def save_node_list(G: nx.Graph, output_path: Path) -> None:
    weighted_degrees = dict(G.degree(weight="weight"))
    node_df = pd.DataFrame(
        [{"node": node, "weighted_degree": weighted_degrees[node]} for node in G.nodes()]
    ).sort_values("weighted_degree", ascending=False)

    node_df.to_csv(output_path, index=False)
    print(f"Saved node list to: {output_path}")


def main():
    print("Loading extracted symptom data...")
    df = load_extracted_symptoms(DATA_PATH)

    required_cols = {"note_id", "subject_id", "symptoms", "cui"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    print("Cleaning note-level symptom lists...")
    df = clean_note_symptoms(df)

    print(f"Usable notes after cleaning: {len(df)}")

    print("Building co-occurrence counts...")
    pair_counter = build_edge_counter(df)

    edge_df = edge_counter_to_dataframe(pair_counter)
    edge_csv_path = OUTPUT_DIR / "symptom_edge_list.csv"
    edge_df.to_csv(edge_csv_path, index=False)
    print(f"Saved edge list to: {edge_csv_path}")

    print("Building NetworkX graph...")
    G = build_networkx_graph(edge_df)

    print_graph_stats(G)

    node_csv_path = OUTPUT_DIR / "symptom_node_list.csv"
    save_node_list(G, node_csv_path)

    graph_img_path = OUTPUT_DIR / "symptom_graph_top_nodes.png"
    visualize_graph(G, graph_img_path, max_nodes=30)


if __name__ == "__main__":
    main()