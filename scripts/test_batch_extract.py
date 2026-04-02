"""
Test batch symptom extraction with a small sample.
Processes first 5 discharge notes to verify the pipeline works.

Usage:
    python scripts/test_batch_extract.py
"""
import os
import sys
import pandas as pd
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set MetaMap paths
os.environ["METAMAP_PATH"] = r"C:\Users\advait\metamap\public_mm_lite\metamaplite.bat"
os.environ["METAMAP_INDEX_PATH"] = r"C:\Users\advait\metamap\public_mm_lite\data\ivf\2022AA\USAbase"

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
    """
    try:
        # Clean text
        cleaned_text = clean_clinical_text(note_text)
        
        # Extract using MetaMapLite
        raw_output = run_metamap(note_text)
        
        # Parse MetaMap output
        symptoms = extract_symptoms(raw_output)
        
        # Filter by semantic type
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
    print("TEST BATCH SYMPTOM EXTRACTION (5 notes)")
    print("=" * 80)
    
    # Load first 5 discharge notes
    print("\nLoading discharge notes...")
    df = load_discharge_notes(nrows=5)
    total_notes = len(df)
    print(f"Loaded {total_notes} discharge notes")
    
    # Extract symptoms from all test notes
    print("\nExtracting and filtering symptoms...")
    all_symptoms = []
    
    for idx, row in df.iterrows():
        print(f"Processing note {idx + 1}/{total_notes}...", end=" ")
        note_text = row["text"]
        note_id = row.get("note_id", idx)
        
        symptoms = extract_and_filter_symptoms(note_text, note_id)
        all_symptoms.extend(symptoms)
        print(f"extracted {len(symptoms)} symptoms")
    
    # Create DataFrame from all symptoms
    print("\nCreating symptom dataset...")
    symptoms_df = pd.DataFrame(all_symptoms)
    
    # Reorder columns
    if not symptoms_df.empty:
        symptoms_df = symptoms_df[['note_id', 'concept_name', 'cui', 'score', 'semantic_types']]
    
    # Print summary statistics
    print("\n" + "=" * 80)
    print("EXTRACTION SUMMARY")
    print("=" * 80)
    print(f"Total notes processed: {total_notes}")
    print(f"Total symptoms extracted: {len(symptoms_df)}")
    print(f"Unique symptoms: {symptoms_df['concept_name'].nunique() if not symptoms_df.empty else 0}")
    print(f"Average symptoms per note: {len(symptoms_df) / total_notes:.1f}")
    
    if not symptoms_df.empty:
        print("\nAll extracted symptoms:")
        print(symptoms_df.to_string())
