import argparse
from pathlib import Path

import numpy as np
import pandas as pd


DEFAULT_EDGE_PATH = Path("results/final_symptom_graph_7820_notes/graph/symptom_edge_list.csv")
DEFAULT_NODE_PATH = Path("results/final_symptom_graph_7820_notes/graph/symptom_node_list.csv")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Random Walk with Restart on the symptom graph."
    )
    parser.add_argument(
        "--edge-input",
        type=Path,
        default=DEFAULT_EDGE_PATH,
        help="Path to the graph edge CSV with weight, jaccard, and lift columns.",
    )
    parser.add_argument(
        "--node-input",
        type=Path,
        default=DEFAULT_NODE_PATH,
        help="Path to the graph node CSV.",
    )
    parser.add_argument(
        "--seeds",
        nargs="+",
        required=True,
        help="Seed symptom labels or CUIs for the restart vector.",
    )
    parser.add_argument(
        "--weight-column",
        type=str,
        default="jaccard",
        choices=["jaccard", "lift", "weight"],
        help="Edge column to use as the RWR transition strength.",
    )
    parser.add_argument(
        "--transition-mode",
        type=str,
        default="standard",
        choices=["standard", "hub-penalized"],
        help="How to convert edge weights into transition probabilities.",
    )
    parser.add_argument(
        "--hub-penalty-alpha",
        type=float,
        default=0.5,
        help="Strength of the hub penalty. Higher values penalize high-strength destination nodes more.",
    )
    parser.add_argument(
        "--min-edge-weight",
        type=int,
        default=2,
        help="Minimum raw co-occurrence support required for an edge to remain in the graph.",
    )
    parser.add_argument(
        "--restart-probability",
        type=float,
        default=0.15,
        help="Restart probability used in RWR iteration.",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=500,
        help="Maximum number of RWR iterations.",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=1e-9,
        help="Convergence tolerance for the L1 delta between iterations.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=25,
        help="How many ranked symptoms to print.",
    )
    parser.add_argument(
        "--include-seeds",
        action="store_true",
        help="Keep seed nodes in the ranked output instead of removing them.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional CSV path for the ranked RWR results.",
    )
    return parser.parse_args()


def resolve_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    return Path.cwd() / path


def load_graph_inputs(edge_path: Path, node_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    edge_csv = resolve_path(edge_path)
    node_csv = resolve_path(node_path)

    if not edge_csv.exists():
        raise FileNotFoundError(f"Missing edge CSV: {edge_csv}")
    if not node_csv.exists():
        raise FileNotFoundError(f"Missing node CSV: {node_csv}")

    edge_df = pd.read_csv(edge_csv)
    node_df = pd.read_csv(node_csv)
    return edge_df, node_df


def filter_graph_edges(edge_df: pd.DataFrame, min_edge_weight: int) -> pd.DataFrame:
    filtered_df = edge_df.copy()
    if min_edge_weight > 1:
        filtered_df = filtered_df[filtered_df["weight"] >= min_edge_weight].copy()
    return filtered_df.reset_index(drop=True)


def build_node_index(node_df: pd.DataFrame, edge_df: pd.DataFrame) -> tuple[list[str], dict[str, int], dict[str, str]]:
    valid_cuis = set(edge_df["source_cui"]).union(edge_df["target_cui"])
    filtered_nodes = node_df[node_df["cui"].isin(valid_cuis)].copy()
    filtered_nodes = filtered_nodes.sort_values(["label", "cui"]).reset_index(drop=True)

    ordered_cuis = filtered_nodes["cui"].tolist()
    cui_to_index = {cui: idx for idx, cui in enumerate(ordered_cuis)}
    label_to_cui = {}
    for _, row in filtered_nodes.iterrows():
        label_to_cui.setdefault(str(row["label"]).lower(), row["cui"])

    return ordered_cuis, cui_to_index, label_to_cui


def build_weighted_adjacency(
    edge_df: pd.DataFrame,
    ordered_cuis: list[str],
    cui_to_index: dict[str, int],
    weight_column: str,
) -> np.ndarray:
    adjacency = np.zeros((len(ordered_cuis), len(ordered_cuis)), dtype=float)

    for _, row in edge_df.iterrows():
        src_idx = cui_to_index[row["source_cui"]]
        tgt_idx = cui_to_index[row["target_cui"]]
        value = float(row[weight_column])

        adjacency[src_idx, tgt_idx] = value
        adjacency[tgt_idx, src_idx] = value

    return adjacency


def build_transition_matrix(
    adjacency: np.ndarray,
    mode: str = "standard",
    hub_penalty_alpha: float = 0.5,
) -> np.ndarray:
    weighted_adjacency = adjacency.copy()

    if mode == "hub-penalized":
        destination_strength = weighted_adjacency.sum(axis=1)
        penalty = np.ones_like(destination_strength)
        nonzero = destination_strength > 0
        penalty[nonzero] = np.power(destination_strength[nonzero], hub_penalty_alpha)
        weighted_adjacency[nonzero, :] = (
            weighted_adjacency[nonzero, :] / penalty[nonzero, np.newaxis]
        )

    column_sums = weighted_adjacency.sum(axis=0)
    transition = np.zeros_like(weighted_adjacency, dtype=float)

    nonzero = column_sums > 0
    transition[:, nonzero] = weighted_adjacency[:, nonzero] / column_sums[nonzero]
    return transition


def resolve_seed_cuis(
    seeds: list[str],
    ordered_cuis: list[str],
    label_to_cui: dict[str, str],
) -> list[str]:
    valid_cuis = set(ordered_cuis)
    resolved = []
    unresolved = []

    for seed in seeds:
        cleaned = seed.strip()
        if not cleaned:
            continue

        if cleaned in valid_cuis:
            resolved.append(cleaned)
            continue

        mapped = label_to_cui.get(cleaned.lower())
        if mapped is not None:
            resolved.append(mapped)
            continue

        unresolved.append(cleaned)

    if unresolved:
        raise ValueError(
            "Could not resolve the following seeds to graph nodes: "
            + ", ".join(unresolved)
        )

    unique_resolved = []
    seen = set()
    for cui in resolved:
        if cui not in seen:
            seen.add(cui)
            unique_resolved.append(cui)
    return unique_resolved


def build_restart_vector(seed_cuis: list[str], cui_to_index: dict[str, int]) -> np.ndarray:
    restart_vector = np.zeros(len(cui_to_index), dtype=float)
    if not seed_cuis:
        raise ValueError("At least one valid seed CUI is required for RWR.")

    mass = 1.0 / len(seed_cuis)
    for cui in seed_cuis:
        restart_vector[cui_to_index[cui]] = mass
    return restart_vector


def run_random_walk_with_restart(
    transition: np.ndarray,
    restart_vector: np.ndarray,
    restart_probability: float = 0.15,
    max_iterations: int = 500,
    tolerance: float = 1e-9,
) -> tuple[np.ndarray, int, float]:
    if not 0 < restart_probability < 1:
        raise ValueError("restart_probability must be between 0 and 1.")

    current = restart_vector.copy()

    for iteration in range(1, max_iterations + 1):
        updated = (
            (1 - restart_probability) * (transition @ current)
            + restart_probability * restart_vector
        )
        delta = np.abs(updated - current).sum()
        current = updated

        if delta < tolerance:
            return current, iteration, delta

    return current, max_iterations, delta


def build_rwr_results(
    scores: np.ndarray,
    ordered_cuis: list[str],
    node_df: pd.DataFrame,
    seed_cuis: list[str],
    include_seeds: bool,
) -> pd.DataFrame:
    filtered_nodes = node_df[node_df["cui"].isin(set(ordered_cuis))].copy()
    filtered_nodes["score"] = filtered_nodes["cui"].map(
        {cui: float(scores[idx]) for idx, cui in enumerate(ordered_cuis)}
    )
    filtered_nodes["is_seed"] = filtered_nodes["cui"].isin(seed_cuis)

    if not include_seeds:
        filtered_nodes = filtered_nodes[~filtered_nodes["is_seed"]].copy()

    return filtered_nodes.sort_values(
        ["score", "note_frequency", "weighted_degree"],
        ascending=[False, False, False],
    ).reset_index(drop=True)


def print_summary(
    seed_cuis: list[str],
    node_df: pd.DataFrame,
    edge_df: pd.DataFrame,
    weight_column: str,
    transition_mode: str,
    hub_penalty_alpha: float,
    restart_probability: float,
    iterations: int,
    delta: float,
    top_results: pd.DataFrame,
) -> None:
    seed_rows = node_df[node_df["cui"].isin(seed_cuis)][["label", "cui"]]

    print("=" * 80)
    print("RANDOM WALK WITH RESTART")
    print("=" * 80)
    print(f"Seed nodes: {', '.join(seed_rows['label'].tolist())}")
    print(f"Seed CUIs: {', '.join(seed_cuis)}")
    print(f"Graph nodes available: {node_df['cui'].nunique()}")
    print(f"Graph edges available: {len(edge_df)}")
    print(f"Transition weight column: {weight_column}")
    print(f"Transition mode: {transition_mode}")
    if transition_mode == "hub-penalized":
        print(f"Hub penalty alpha: {hub_penalty_alpha}")
    print(f"Restart probability: {restart_probability}")
    print(f"Iterations run: {iterations}")
    print(f"Final delta: {delta:.3e}")

    if top_results.empty:
        print("\nNo ranked symptoms found after filtering.")
        return

    printable = top_results[
        ["label", "cui", "score", "note_frequency", "weighted_degree", "is_seed"]
    ].copy()
    printable["score"] = printable["score"].map(lambda value: f"{value:.6f}")

    print("\nTop ranked symptoms:")
    print(printable.to_string(index=False))


def main() -> None:
    args = parse_args()

    edge_df, node_df = load_graph_inputs(args.edge_input, args.node_input)
    edge_df = filter_graph_edges(edge_df, args.min_edge_weight)

    ordered_cuis, cui_to_index, label_to_cui = build_node_index(node_df, edge_df)
    seed_cuis = resolve_seed_cuis(args.seeds, ordered_cuis, label_to_cui)

    adjacency = build_weighted_adjacency(
        edge_df=edge_df,
        ordered_cuis=ordered_cuis,
        cui_to_index=cui_to_index,
        weight_column=args.weight_column,
    )
    transition = build_transition_matrix(
        adjacency,
        mode=args.transition_mode,
        hub_penalty_alpha=args.hub_penalty_alpha,
    )
    restart_vector = build_restart_vector(seed_cuis, cui_to_index)
    scores, iterations, delta = run_random_walk_with_restart(
        transition=transition,
        restart_vector=restart_vector,
        restart_probability=args.restart_probability,
        max_iterations=args.max_iterations,
        tolerance=args.tolerance,
    )

    results_df = build_rwr_results(
        scores=scores,
        ordered_cuis=ordered_cuis,
        node_df=node_df,
        seed_cuis=seed_cuis,
        include_seeds=args.include_seeds,
    )

    top_results = results_df.head(args.top_k)
    print_summary(
        seed_cuis=seed_cuis,
        node_df=node_df,
        edge_df=edge_df,
        weight_column=args.weight_column,
        transition_mode=args.transition_mode,
        hub_penalty_alpha=args.hub_penalty_alpha,
        restart_probability=args.restart_probability,
        iterations=iterations,
        delta=delta,
        top_results=top_results,
    )

    if args.output is not None:
        output_path = resolve_path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        results_df.to_csv(output_path, index=False)
        print(f"\nSaved RWR rankings to: {output_path}")


if __name__ == "__main__":
    main()
