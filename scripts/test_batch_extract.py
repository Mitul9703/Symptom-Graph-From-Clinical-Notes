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
    
    # Load first 5 discharge notes with subject_id mapping
    print("\nLoading discharge notes...")
    df = load_discharge_notes(nrows=5)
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
        
        symptoms = extract_and_filter_symptoms(note_text, note_id)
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
        for note_id, group in symptoms_df.groupby('note_id'):
            subject_id = group['subject_id'].iloc[0]
            symptoms_list = group['concept_name'].tolist()
            unique_symptoms = list(set(symptoms_list))
            duplicates = len(symptoms_list) - len(unique_symptoms)
            
            print(f"\n{note_id} (Subject ID: {subject_id}): ({len(symptoms_list)} total, {len(unique_symptoms)} unique)")
            if duplicates > 0:
                print(f"  ⚠ {duplicates} duplicate symptom(s) found!")
            for _, row in group.iterrows():
                print(f"  [{row['cui']}] - {row['concept_name']}")
        
        # Group by note_id for CSV and create lists of symptoms and CUIs
        grouped_df = symptoms_df.groupby(['note_id', 'subject_id']).agg({
            'concept_name': list,
            'cui': list
        }).reset_index()
        grouped_df.columns = ['note_id', 'subject_id', 'symptoms', 'cui']
        
        # Save to CSV file in results directory
        results_dir = Path(__file__).parent.parent / "results"
        results_dir.mkdir(exist_ok=True)
        csv_path = results_dir / "symptoms_extract.csv"
        grouped_df.to_csv(csv_path, index=False)
        print("\n" + "=" * 80)
        print(f"CSV saved: {csv_path}")
