"""
Batch symptom extraction script.
Processes ALL discharge notes from MIMIC-IV and saves extracted symptoms to CSV.

This script:
1. Loads all discharge notes
2. Extracts medical concepts using MetaMapLite
3. Filters to keep only Sign/Symptom and Mental/Behavioral types
4. Removes negated symptoms using negation detection
5. Saves to results/extracted_symptoms.csv

NOTE: This will take a long time (~hours) since MetaMapLite is slow.
For testing, use: python scripts/test_batch_extract.py (processes 5 notes(can be changed in the code))

Usage:
    python scripts/batch_extract_symptoms.py
    
Output:
    results/extracted_symptoms.csv
    
CSV Schema:
    - note_id: Unique discharge note identifier
    - concept_name: Standardized medical concept name
    - cui: UMLS Concept Unique Identifier
    - score: MetaMapLite confidence score
    - semantic_types: MetaMap semantic type codes (e.g., [sosy] = Sign/Symptom)
"""
import os
import sys
import pandas as pd
from pathlib import Path

# Try to import tqdm for progress bar, fallback if not available
try:
    from tqdm import tqdm
except ImportError:
    # Simple fallback without progress bar
    def tqdm(iterable, **kwargs):
        return iterable

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set MetaMap paths using relative paths
project_root = Path(__file__).parent.parent
os.environ["METAMAP_PATH"] = str(project_root / "software_folder" / "metamap" / "public_mm_lite" / "metamaplite.bat")
os.environ["METAMAP_INDEX_PATH"] = str(project_root / "software_folder" / "metamap" / "public_mm_lite" / "data" / "ivf" / "2022AA" / "USAbase")

from src.extraction.extract_symptoms import (
    run_metamap, 
    extract_symptoms, 
    is_negated,
    filter_symptom_semantic_types,
    clean_clinical_text
)
from src.data.load_data import load_discharge_notes


def extract_and_filter_symptoms(note_text: str, note_id: int) -> list[dict]:
    """
    Extract symptoms from a note and apply negation detection and semantic filtering.
    
    Args:
        note_text: Full clinical note text
        note_id: Unique identifier for the note
        
    Returns:
        List of filtered symptom dicts
    """
    try:
        # Clean text
        cleaned_text = clean_clinical_text(note_text)
        
        # Extract using MetaMapLite
        raw_output = run_metamap(note_text)
        
        # Parse MetaMap output
        symptoms = extract_symptoms(raw_output)
        
        # Filter by semantic type (keep only symptoms and behavioral dysfunctions)
        symptoms = filter_symptom_semantic_types(symptoms)
        
        # Remove negated symptoms
        filtered_symptoms = []
        for symptom in symptoms:
            if not is_negated(cleaned_text, symptom['concept_name']):
                symptom['note_id'] = note_id
                filtered_symptoms.append(symptom)
        
        return filtered_symptoms
    
    except Exception as e:
        print(f"Error processing note {note_id}: {str(e)}")
        return []


if __name__ == "__main__":
    print("=" * 80)
    print("BATCH SYMPTOM EXTRACTION FROM DISCHARGE NOTES")
    print("=" * 80)
    
    # Create results directory if it doesn't exist
    results_dir = Path("results")
    results_dir.mkdir(exist_ok=True)
    
    # Load all discharge notes
    print("\nLoading discharge notes...")
    df = load_discharge_notes()
    total_notes = len(df)
    print(f"Loaded {total_notes} discharge notes")
    
    # Extract symptoms from all notes
    print("\nExtracting and filtering symptoms...")
    all_symptoms = []
    
    for idx, row in tqdm(df.iterrows(), total=total_notes, desc="Processing notes"):
        note_text = row["text"]
        note_id = row.get("note_id", idx)  # Use note_id if available, else use index
        
        symptoms = extract_and_filter_symptoms(note_text, note_id)
        all_symptoms.extend(symptoms)
    
    # Create DataFrame from all symptoms
    print("\nCreating symptom dataset...")
    symptoms_df = pd.DataFrame(all_symptoms)
    
    # Reorder columns for clarity
    if not symptoms_df.empty:
        symptoms_df = symptoms_df[['note_id', 'concept_name', 'cui', 'score', 'semantic_types']]
    
    # Save to CSV
    output_path = results_dir / "extracted_symptoms.csv"
    symptoms_df.to_csv(output_path, index=False)
    
    # Print summary statistics
    print("\n" + "=" * 80)
    print("EXTRACTION SUMMARY")
    print("=" * 80)
    print(f"Total notes processed: {total_notes}")
    print(f"Total symptoms extracted: {len(symptoms_df)}")
    print(f"Unique symptoms: {symptoms_df['concept_name'].nunique() if not symptoms_df.empty else 0}")
    print(f"Average symptoms per note: {len(symptoms_df) / total_notes:.1f}")
    print(f"\nDataset saved to: {output_path}")
    
    if not symptoms_df.empty:
        print("\nTop 10 most frequent symptoms:")
        top_symptoms = symptoms_df['concept_name'].value_counts().head(10)
        for i, (symptom, count) in enumerate(top_symptoms.items(), 1):
            print(f"  {i}. {symptom} (n={count})")
