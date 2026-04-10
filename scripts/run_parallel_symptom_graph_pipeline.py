"""
Run the symptom extraction and graph construction pipeline with parallel note processing.

Usage:
    python scripts/run_parallel_symptom_graph_pipeline.py
    python scripts/run_parallel_symptom_graph_pipeline.py --nrows 200 --max-workers 4
    python scripts/run_parallel_symptom_graph_pipeline.py --nrows 500 --max-workers 8 --run-name sample500_parallel
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).parent.parent
os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl")
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_env_file
from src.data.load_data import load_discharge_notes
from src.extraction.extract_symptoms import (
    clean_clinical_text,
    extract_symptoms,
    filter_symptom_semantic_types,
    get_negation_candidates,
    is_negated,
    normalize_semantic_types,
    run_metamap,
)
from src.graph.build_graph import (
    build_edge_counter,
    build_label_map,
    build_networkx_graph,
    build_node_frequency,
    clean_note_symptoms,
    edge_counter_to_dataframe,
    filter_edge_dataframe,
    filter_notes_by_node_frequency,
    print_graph_stats,
    save_node_list,
    visualize_graph,
)
from src.vocabulary.curated_filter import filter_extracted_symptoms


load_env_file()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run symptom extraction and graph construction in parallel."
    )
    parser.add_argument(
        "--nrows",
        type=int,
        default=200,
        help="Number of discharge notes to process.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=4,
        help="Number of parallel note-extraction workers to run at once.",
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
        default=["sosy"],
        help="Allowed semantic types passed to extraction, e.g. sosy or sosy menp.",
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
        help="Optional folder name under results/pipeline_runs/parallel/.",
    )
    parser.add_argument(
        "--resume-run",
        type=str,
        default=None,
        help="Resume and append to an existing run folder under results/pipeline_runs/parallel/.",
    )
    parser.add_argument(
        "--skip-visualization",
        action="store_true",
        help="Skip PNG graph rendering and only write graph CSV outputs.",
    )
    return parser.parse_args()


def format_score(value: float) -> str:
    return str(value).replace(".", "p")


def make_run_name(args: argparse.Namespace) -> str:
    if args.resume_run:
        return args.resume_run
    if args.run_name:
        return args.run_name
    return (
        f"parallel_n{args.nrows}"
        f"_w{args.max_workers}"
        f"_score{format_score(args.min_score)}"
        f"_st{'-'.join(args.semantic_types)}"
        f"_mmneg{int(args.use_metamap_negation)}"
        f"_pyneg{int(not args.skip_python_negation)}"
        f"_node{args.min_node_frequency}"
        f"_edge{args.min_edge_weight}"
    )


def process_note(record: dict) -> list[dict]:
    """
    Worker-safe function that processes exactly one note.
    """
    load_env_file()

    cleaned_text = clean_clinical_text(record["text"])
    raw_output = run_metamap(
        record["text"],
        use_context_negation=record["use_metamap_negation"],
    )
    symptoms = extract_symptoms(raw_output)
    symptoms = filter_symptom_semantic_types(
        symptoms,
        allowed_types=record["allowed_semantic_types"],
    )
    symptoms = filter_extracted_symptoms(symptoms)

    if record["min_score"] is not None:
        symptoms = [symptom for symptom in symptoms if symptom["score"] >= record["min_score"]]

    filtered_symptoms = []
    for symptom in symptoms:
        if not record["skip_python_negation"]:
            negation_candidates = get_negation_candidates(symptom)
            if is_negated(cleaned_text, negation_candidates):
                continue

        symptom["note_id"] = record["note_id"]
        symptom["subject_id"] = record["subject_id"]
        filtered_symptoms.append(symptom)

    return filtered_symptoms


def build_graph_outputs(
    grouped_csv_path: Path,
    output_dir: Path,
    min_node_frequency: int,
    min_edge_weight: int,
    max_visualize_nodes: int,
    skip_visualization: bool,
) -> None:
    df = pd.read_csv(grouped_csv_path)
    required_cols = {"note_id", "subject_id", "symptoms", "cui"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    print("Cleaning note-level symptom lists...")
    df = clean_note_symptoms(df)
    label_map = build_label_map(df)
    node_frequency = build_node_frequency(df)

    if min_node_frequency > 1:
        print(f"Applying minimum node frequency filter: {min_node_frequency}")
        df = filter_notes_by_node_frequency(df, node_frequency, min_node_frequency)
        label_map = build_label_map(df)
        node_frequency = build_node_frequency(df)

    print(f"Usable notes after cleaning: {len(df)}")
    print("Building co-occurrence counts...")
    pair_counter = build_edge_counter(df)

    edge_df = edge_counter_to_dataframe(pair_counter, label_map)
    edge_df = filter_edge_dataframe(edge_df, min_edge_weight)
    edge_csv_path = output_dir / "symptom_edge_list.csv"
    edge_df.to_csv(edge_csv_path, index=False)
    print(f"Saved edge list to: {edge_csv_path}")

    print("Building NetworkX graph...")
    graph = build_networkx_graph(edge_df)
    print_graph_stats(graph, label_map)

    filtered_node_frequency = {node: node_frequency[node] for node in graph.nodes()}
    node_csv_path = output_dir / "symptom_node_list.csv"
    save_node_list(graph, label_map, filtered_node_frequency, node_csv_path)

    if skip_visualization:
        print("Skipping graph visualization.")
    else:
        graph_img_path = output_dir / "symptom_graph_top_nodes.png"
        visualize_graph(
            graph,
            label_map,
            graph_img_path,
            max_nodes=max_visualize_nodes,
        )


def load_processed_note_ids(progress_path: Path) -> set[str]:
    if not progress_path.exists():
        return set()

    try:
        payload = json.loads(progress_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()

    processed = payload.get("processed_note_ids", [])
    return {str(note_id) for note_id in processed}


def save_processed_note_ids(progress_path: Path, processed_note_ids: set[str]) -> None:
    payload = {
        "processed_note_ids": sorted(processed_note_ids),
        "processed_count": len(processed_note_ids),
    }
    progress_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main() -> None:
    args = parse_args()
    if args.max_workers < 1:
        raise ValueError("--max-workers must be at least 1")

    run_name = make_run_name(args)
    run_dir = PROJECT_ROOT / "results" / "pipeline_runs" / "parallel" / run_name
    graph_dir = run_dir / "graph"
    run_dir.mkdir(parents=True, exist_ok=True)
    graph_dir.mkdir(parents=True, exist_ok=True)

    grouped_output = run_dir / "symptoms_extract.csv"
    detailed_output = run_dir / "symptoms_extract_detailed.csv"
    progress_output = run_dir / "processed_note_ids.json"

    allowed_semantic_types = normalize_semantic_types(args.semantic_types)

    print("=" * 80)
    print("PARALLEL SYMPTOM GRAPH PIPELINE")
    print("=" * 80)
    print(f"Run directory: {run_dir}")
    if args.resume_run:
        print(f"resume_run: {args.resume_run}")
    print(f"nrows: {args.nrows}")
    print(f"max_workers: {args.max_workers}")
    print(f"min_score: {args.min_score}")
    print(f"semantic_types: {', '.join(args.semantic_types)}")
    print(f"use_metamap_negation: {args.use_metamap_negation}")
    print(f"skip_python_negation: {args.skip_python_negation}")
    print(f"min_node_frequency: {args.min_node_frequency}")
    print(f"min_edge_weight: {args.min_edge_weight}")

    print("\nLoading discharge notes...")
    df = load_discharge_notes(nrows=args.nrows)
    loaded_notes = len(df)
    print(f"Loaded {loaded_notes} discharge notes")

    existing_detailed_df = pd.DataFrame(
        columns=["subject_id", "note_id", "concept_name", "cui", "score", "semantic_types"]
    )
    processed_note_ids = load_processed_note_ids(progress_output)

    if args.resume_run and detailed_output.exists():
        existing_detailed_df = pd.read_csv(detailed_output)
        print(f"Found {len(processed_note_ids)} previously processed notes in existing run output")

    if processed_note_ids:
        df = df[~df["note_id"].astype(str).isin(processed_note_ids)].copy()
        print(f"Remaining notes to process after resume filter: {len(df)}")

    if df.empty:
        print("No new notes to process. Rebuilding graph from existing merged outputs...")
        build_graph_outputs(
            grouped_csv_path=grouped_output,
            output_dir=graph_dir,
            min_node_frequency=args.min_node_frequency,
            min_edge_weight=args.min_edge_weight,
            max_visualize_nodes=args.max_visualize_nodes,
            skip_visualization=args.skip_visualization,
        )
        print("\n" + "=" * 80)
        print("PIPELINE COMPLETE")
        print("=" * 80)
        print(f"Grouped extraction: {grouped_output}")
        print(f"Detailed extraction: {detailed_output}")
        print(f"Processed note tracking: {progress_output}")
        print(f"Graph directory: {graph_dir}")
        return

    total_notes = len(df)
    print(f"Submitting {total_notes} notes to workers...")

    records = []
    for _, row in df.iterrows():
        records.append(
            {
                "note_id": row.get("note_id"),
                "subject_id": row.get("subject_id"),
                "text": row["text"],
                "min_score": args.min_score,
                "allowed_semantic_types": allowed_semantic_types,
                "use_metamap_negation": args.use_metamap_negation,
                "skip_python_negation": args.skip_python_negation,
            }
        )

    print("\nExtracting and filtering symptoms in parallel...")
    all_symptoms: list[dict] = []
    completed = 0

    # Each worker spends most of its time in an external MetaMap subprocess, so
    # thread-based orchestration still gives true concurrent note extraction.
    with ThreadPoolExecutor(max_workers=args.max_workers) as executor:
        future_to_note = {
            executor.submit(process_note, record): record["note_id"]
            for record in records
        }

        for future in as_completed(future_to_note):
            note_id = future_to_note[future]
            symptoms = future.result()
            all_symptoms.extend(symptoms)
            processed_note_ids.add(str(note_id))
            completed += 1
            print(
                f"Completed {completed}/{total_notes} notes "
                f"(note_id={note_id}, extracted={len(symptoms)})"
            )

    print("\nCreating merged output files...")
    symptoms_df = pd.DataFrame(all_symptoms)

    if symptoms_df.empty:
        new_detailed_df = pd.DataFrame(
            columns=["subject_id", "note_id", "concept_name", "cui", "score", "semantic_types"]
        )
    else:
        new_detailed_df = symptoms_df[
            ["subject_id", "note_id", "concept_name", "cui", "score", "semantic_types"]
        ].copy()

    detailed_df = pd.concat([existing_detailed_df, new_detailed_df], ignore_index=True)
    if detailed_df.empty:
        grouped_df = pd.DataFrame(columns=["note_id", "subject_id", "symptoms", "cui"])
    else:
        grouped_df = (
            detailed_df.groupby(["note_id", "subject_id"], dropna=False)
            .agg({"concept_name": list, "cui": list})
            .reset_index()
        )
        grouped_df.columns = ["note_id", "subject_id", "symptoms", "cui"]

    detailed_df.to_csv(detailed_output, index=False)
    grouped_df.to_csv(grouped_output, index=False)
    save_processed_note_ids(progress_output, processed_note_ids)

    print("\n" + "=" * 80)
    print("EXTRACTION SUMMARY")
    print("=" * 80)
    print(f"Notes processed this run: {total_notes}")
    print(f"Total notes in merged output: {grouped_df['note_id'].nunique() if not grouped_df.empty else 0}")
    print(f"Total symptoms extracted in merged output: {len(detailed_df)}")
    print(
        f"Unique symptoms: "
        f"{detailed_df['concept_name'].nunique() if not detailed_df.empty else 0}"
    )
    merged_note_count = grouped_df['note_id'].nunique() if not grouped_df.empty else 0
    avg_per_note = (len(detailed_df) / merged_note_count) if merged_note_count else 0.0
    print(f"Average symptoms per note: {avg_per_note:.1f}")
    print(f"\nGrouped CSV saved: {grouped_output}")
    print(f"Detailed CSV saved: {detailed_output}")
    print(f"Processed note tracking saved: {progress_output}")

    print("\nBuilding graph outputs...")
    graph_env = os.environ.copy()
    graph_env.setdefault("MPLCONFIGDIR", "/tmp/mpl")
    os.environ.update(graph_env)

    build_graph_outputs(
        grouped_csv_path=grouped_output,
        output_dir=graph_dir,
        min_node_frequency=args.min_node_frequency,
        min_edge_weight=args.min_edge_weight,
        max_visualize_nodes=args.max_visualize_nodes,
        skip_visualization=args.skip_visualization,
    )

    print("\n" + "=" * 80)
    print("PIPELINE COMPLETE")
    print("=" * 80)
    print(f"Grouped extraction: {grouped_output}")
    print(f"Detailed extraction: {detailed_output}")
    print(f"Processed note tracking: {progress_output}")
    print(f"Graph directory: {graph_dir}")


if __name__ == "__main__":
    main()
