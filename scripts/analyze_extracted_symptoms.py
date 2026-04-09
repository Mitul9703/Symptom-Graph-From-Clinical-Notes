"""
Analyze extracted symptom CSVs to guide graph filtering decisions.

Usage:
    python scripts/analyze_extracted_symptoms.py
    python scripts/analyze_extracted_symptoms.py --input results/symptoms_extract_100.csv
    python scripts/analyze_extracted_symptoms.py --detailed-input results/symptoms_extract_100_detailed.csv
    python scripts/analyze_extracted_symptoms.py --min-score 1.0
"""
import argparse
import ast
from collections import Counter
from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.graph.build_graph import (
    build_edge_counter,
    build_concept_pairs_for_note,
    build_label_map,
    build_networkx_graph,
    edge_counter_to_dataframe,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Summarize extracted symptom data for filtering analysis."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("results/symptoms_extract.csv"),
        help="Path to the grouped note-level symptom CSV.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=25,
        help="How many top items to print per section.",
    )
    parser.add_argument(
        "--detailed-input",
        type=Path,
        default=Path("results/symptoms_extract_detailed.csv"),
        help="Optional mention-level CSV with score and semantic_types columns.",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=None,
        help="Optional minimum score applied to detailed mention rows before analysis.",
    )
    return parser.parse_args()


def parse_list(value):
    if pd.isna(value):
        return []
    if isinstance(value, list):
        return value
    return ast.literal_eval(value)


def count_items(series: pd.Series) -> Counter:
    counts = Counter()
    for values in series:
        counts.update(values)
    return counts


def clean_note_level_df(df: pd.DataFrame) -> pd.DataFrame:
    clean_df = df.copy()
    clean_df["concept_pairs"] = clean_df.apply(build_concept_pairs_for_note, axis=1)
    clean_df["concept_pairs"] = clean_df["concept_pairs"].apply(
        lambda pairs: sorted(pairs, key=lambda x: x[1])
    )
    clean_df["symptoms"] = clean_df["concept_pairs"].apply(lambda pairs: [label for _, label in pairs])
    clean_df["cui"] = clean_df["concept_pairs"].apply(lambda pairs: [cui for cui, _ in pairs])
    clean_df = clean_df[clean_df["concept_pairs"].apply(len) >= 2].copy()
    return clean_df


def regroup_detailed_mentions(detailed_df: pd.DataFrame) -> pd.DataFrame:
    grouped_df = (
        detailed_df.groupby(["note_id", "subject_id"], dropna=False)
        .agg({"concept_name": list, "cui": list})
        .reset_index()
    )
    grouped_df.columns = ["note_id", "subject_id", "symptoms", "cui"]
    return grouped_df


def print_counter(title: str, counter: Counter, limit: int) -> None:
    print("\n" + title)
    print("-" * len(title))
    for item, count in counter.most_common(limit):
        print(f"{count:>5}  {item}")


def main() -> None:
    args = parse_args()
    input_path = args.input
    if not input_path.is_absolute():
        input_path = Path(__file__).parent.parent / input_path

    detailed_path = args.detailed_input
    if not detailed_path.is_absolute():
        detailed_path = Path(__file__).parent.parent / detailed_path

    detailed_df = None
    if detailed_path.exists():
        detailed_df = pd.read_csv(detailed_path)
        if "score" in detailed_df.columns:
            detailed_df = detailed_df.copy()
            detailed_df["score"] = pd.to_numeric(detailed_df["score"], errors="coerce")
            if args.min_score is not None:
                detailed_df = detailed_df[detailed_df["score"] >= args.min_score].copy()

    if detailed_df is not None:
        df = regroup_detailed_mentions(detailed_df)
    else:
        df = pd.read_csv(input_path)
        required_cols = {"note_id", "subject_id", "symptoms", "cui"}
        missing = required_cols - set(df.columns)
        if missing:
            raise ValueError(f"Missing required columns: {missing}")
        df = df.copy()
        df["symptoms"] = df["symptoms"].apply(parse_list)
        df["cui"] = df["cui"].apply(parse_list)

    df["symptom_count"] = df["symptoms"].apply(len)
    df["unique_symptom_count"] = df["symptoms"].apply(lambda values: len(set(values)))

    symptom_counts = count_items(df["symptoms"])
    cui_counts = count_items(df["cui"])

    clean_df = clean_note_level_df(df[["note_id", "subject_id", "symptoms", "cui"]])
    label_map = build_label_map(clean_df)
    edge_counter = build_edge_counter(clean_df)
    edge_df = edge_counter_to_dataframe(edge_counter, label_map)
    graph = build_networkx_graph(edge_df)

    print("=" * 80)
    print("EXTRACTION AUDIT")
    print("=" * 80)
    print(f"Input file: {input_path}")
    if args.min_score is not None:
        print(f"Minimum score filter: {args.min_score}")
    print(f"Notes in CSV: {len(df)}")
    print(f"Usable notes for graph: {len(clean_df)}")
    print(f"Total symptom mentions: {sum(df['symptom_count'])}")
    print(f"Unique symptom names: {len(symptom_counts)}")
    print(f"Unique CUIs: {len(cui_counts)}")
    print(f"Average symptoms per note: {df['symptom_count'].mean():.2f}")
    print(f"Average unique symptoms per note: {df['unique_symptom_count'].mean():.2f}")
    print(f"Graph nodes: {graph.number_of_nodes()}")
    print(f"Graph edges: {graph.number_of_edges()}")

    print_counter("Top Symptom Names", symptom_counts, args.top_k)
    print_counter("Top CUIs", cui_counts, args.top_k)

    if detailed_df is not None:
        print(f"\nDetailed input file: {detailed_path}")
        print(f"Detailed rows after filtering: {len(detailed_df)}")

        if "semantic_types" in detailed_df.columns:
            semantic_counts = (
                detailed_df["semantic_types"].fillna("MISSING").value_counts()
            )
            print("\nTop Semantic Types")
            print("------------------")
            for semantic_type, count in semantic_counts.head(args.top_k).items():
                print(f"{count:>5}  {semantic_type}")

        if "score" in detailed_df.columns:
            score_series = detailed_df["score"].dropna()
            if not score_series.empty:
                print("\nScore Summary")
                print("-------------")
                print(f"Min: {score_series.min():.2f}")
                print(f"25th percentile: {score_series.quantile(0.25):.2f}")
                print(f"Median: {score_series.median():.2f}")
                print(f"75th percentile: {score_series.quantile(0.75):.2f}")
                print(f"Max: {score_series.max():.2f}")

            low_score_df = detailed_df.sort_values("score", ascending=True).head(args.top_k)
            if not low_score_df.empty:
                print("\nLowest-Score Concepts")
                print("---------------------")
                printable = low_score_df[["concept_name", "cui", "semantic_types", "score"]]
                print(printable.to_string(index=False))

    print("\nTop Weighted Edges")
    print("------------------")
    if edge_df.empty:
        print("No edges generated.")
    else:
        print(edge_df.head(args.top_k).to_string(index=False))


if __name__ == "__main__":
    main()
