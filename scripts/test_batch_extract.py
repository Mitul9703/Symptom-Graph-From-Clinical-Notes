"""
Test batch symptom extraction with a small sample.
Processes first 5 discharge notes to verify the pipeline works.

Usage:
    python scripts/test_batch_extract.py
    python scripts/test_batch_extract.py --nrows 100
    python scripts/test_batch_extract.py --nrows 100 --output results/symptoms_extract_100.csv
"""
import argparse
import os
import sys
import pandas as pd
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import load_env_file

load_env_file()

from src.extraction.extract_symptoms import (
    run_metamap, 
    extract_symptoms, 
    get_negation_candidates,
    is_negated,
    filter_symptom_semantic_types,
    clean_clinical_text,
    normalize_semantic_types,
)
from src.data.load_data import load_discharge_notes
from src.vocabulary.curated_filter import filter_extracted_symptoms


def extract_and_filter_symptoms(
    note_text: str,
    note_id: int,
    min_score: float | None = None,
    allowed_semantic_types: list[str] | None = None,
    use_context_negation: bool = False,
    skip_python_negation: bool = False,
) -> list[dict]:
    """
    Extract symptoms from a note and apply negation detection and semantic filtering.
    """
    try:
        # Clean text
        cleaned_text = clean_clinical_text(note_text)
        
        # Extract using MetaMapLite
        raw_output = run_metamap(
            note_text,
            use_context_negation=use_context_negation,
        )
        
        # Parse MetaMap output
        symptoms = extract_symptoms(raw_output)
        
        # Filter by semantic type
        symptoms = filter_symptom_semantic_types(
            symptoms,
            allowed_types=allowed_semantic_types,
        )
        symptoms = filter_extracted_symptoms(symptoms)

        if min_score is not None:
            symptoms = [symptom for symptom in symptoms if symptom["score"] >= min_score]
        
        # Remove negated symptoms
        filtered_symptoms = []
        for symptom in symptoms:
            if skip_python_negation:
                symptom['note_id'] = note_id
                filtered_symptoms.append(symptom)
                continue

            negation_candidates = get_negation_candidates(symptom)
            if not is_negated(cleaned_text, negation_candidates):
                symptom['note_id'] = note_id
                filtered_symptoms.append(symptom)
        
        return filtered_symptoms
    
    except Exception as e:
        print(f"Error processing note {note_id}: {str(e)}")
        return []


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract symptoms from a test subset of discharge notes."
    )
    parser.add_argument(
        "--nrows",
        type=int,
        default=5,
        help="Number of discharge notes to process.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results/symptoms_extract.csv"),
        help="Path to the grouped note-level CSV output.",
    )
    parser.add_argument(
        "--detailed-output",
        type=Path,
        default=Path("results/symptoms_extract_detailed.csv"),
        help="Path to the mention-level CSV output with scores and semantic types.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Skip per-note concept printing and show only summary output.",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=None,
        help="Optional minimum MetaMap score to keep a concept.",
    )
    parser.add_argument(
        "--semantic-types",
        nargs="+",
        default=None,
        help="Allowed semantic types, e.g. sosy menp or [sosy] [menp]. Default: sosy menp.",
    )
    parser.add_argument(
        "--use-metamap-negation",
        action="store_true",
        help="Pass --usecontext to MetaMapLite.",
    )
    parser.add_argument(
        "--skip-python-negation",
        action="store_true",
        help="Skip the custom Python negation filter after MetaMap extraction.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    print("=" * 80)
    print(f"TEST BATCH SYMPTOM EXTRACTION ({args.nrows} notes)")
    print("=" * 80)

    allowed_semantic_types = normalize_semantic_types(args.semantic_types)
    
    # Load a test subset of discharge notes with subject_id mapping
    print("\nLoading discharge notes...")
    df = load_discharge_notes(nrows=args.nrows)
    total_notes = len(df)
    print(f"Loaded {total_notes} discharge notes")
    
    # Create mapping of note_id to subject_id
    note_to_subject = dict(zip(df['note_id'], df['subject_id']))
    
    # Extract symptoms from all test notes
    print("\nExtracting and filtering symptoms...")
    all_symptoms = []
    
    for idx, row in df.iterrows():
        print(f"Processing note {idx + 1}/{total_notes}...", end=" ")
        note_text = row["text"]
        note_id = row.get("note_id", idx)
        subject_id = row.get("subject_id", None)
        
        symptoms = extract_and_filter_symptoms(
            note_text,
            note_id,
            min_score=args.min_score,
            allowed_semantic_types=allowed_semantic_types,
            use_context_negation=args.use_metamap_negation,
            skip_python_negation=args.skip_python_negation,
        )
        # Add subject_id to each symptom
        for symptom in symptoms:
            symptom['subject_id'] = subject_id
        all_symptoms.extend(symptoms)
        print(f"extracted {len(symptoms)} symptoms")
    
    # Create DataFrame from all symptoms
    print("\nCreating symptom dataset...")
    symptoms_df = pd.DataFrame(all_symptoms)
    
    # Select columns for display and CSV output
    if not symptoms_df.empty:
        detailed_df = symptoms_df[
            ['subject_id', 'note_id', 'concept_name', 'cui', 'score', 'semantic_types']
        ].copy()
        symptoms_df = symptoms_df[['subject_id', 'note_id', 'concept_name', 'cui']]
    
    # Print summary statistics
    print("\n" + "=" * 80)
    print("EXTRACTION SUMMARY")
    print("=" * 80)
    print(f"Total notes processed: {total_notes}")
    print(f"Total symptoms extracted: {len(symptoms_df)}")
    print(f"Unique symptoms: {symptoms_df['concept_name'].nunique() if not symptoms_df.empty else 0}")
    print(f"Average symptoms per note: {len(symptoms_df) / total_notes:.1f}")
    
    if not symptoms_df.empty:
        print("\nExtracted symptoms by note:")
        # Group by note_id and display symptoms
        if not args.quiet:
            for note_id, group in symptoms_df.groupby('note_id'):
                subject_id = group['subject_id'].iloc[0]
                symptoms_list = group['concept_name'].tolist()
                unique_symptoms = list(set(symptoms_list))
                duplicates = len(symptoms_list) - len(unique_symptoms)
                
                print(f"\n{note_id} (Subject ID: {subject_id}): ({len(symptoms_list)} total, {len(unique_symptoms)} unique)")
                if duplicates > 0:
                    print(f"  WARNING: {duplicates} duplicate symptom(s) found!")
                for _, row in group.iterrows():
                    print(f"  [{row['cui']}] - {row['concept_name']}")
        
        # Group by note_id for CSV and create lists of symptoms and CUIs
        grouped_df = symptoms_df.groupby(['note_id', 'subject_id']).agg({
            'concept_name': list,
            'cui': list
        }).reset_index()
        grouped_df.columns = ['note_id', 'subject_id', 'symptoms', 'cui']
        
        # Save to CSV file in results directory
        csv_path = Path(args.output)
        if not csv_path.is_absolute():
            csv_path = Path(__file__).parent.parent / csv_path
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        grouped_df.to_csv(csv_path, index=False)

        detailed_path = Path(args.detailed_output)
        if not detailed_path.is_absolute():
            detailed_path = Path(__file__).parent.parent / detailed_path
        detailed_path.parent.mkdir(parents=True, exist_ok=True)
        detailed_df.to_csv(detailed_path, index=False)
        print("\n" + "=" * 80)
        print(f"CSV saved: {csv_path}")
        print(f"Detailed CSV saved: {detailed_path}")
