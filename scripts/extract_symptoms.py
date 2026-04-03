"""
Script to extract symptoms from discharge notes using MetaMapLite.
Run this instead of manually setting environment variables.
"""
import os
import sys

# Add parent directory to path so imports work
sys.path.insert(0, str(os.path.dirname(os.path.dirname(__file__))))

# Set MetaMap paths using relative paths
from pathlib import Path
project_root = Path(__file__).parent.parent
os.environ["METAMAP_PATH"] = str(project_root / "software_folder" / "metamap" / "public_mm_lite" / "metamaplite.bat")
os.environ["METAMAP_INDEX_PATH"] = str(project_root / "software_folder" / "metamap" / "public_mm_lite" / "data" / "ivf" / "2022AA" / "USAbase")

# Run the extraction module
from src.extraction.extract_symptoms import (
    run_metamap, 
    extract_symptoms, 
    is_negated,
    filter_symptom_semantic_types,
    clean_clinical_text
)
from src.data.load_data import load_discharge_notes

if __name__ == "__main__":
    df = load_discharge_notes(nrows=1)
    note_text = df.loc[0, "text"]

    print("=" * 80)
    print("CLEANED CLINICAL TEXT (for extraction):")
    print("=" * 80)
    cleaned_text = clean_clinical_text(note_text[:2000])
    print(cleaned_text)
    print("\n" + "=" * 80)
    print("EXTRACTED & FILTERED SYMPTOMS:")
    print("=" * 80)
    
    raw_output = run_metamap(note_text[:2000])
    
    # Extract raw symptoms
    symptoms = extract_symptoms(raw_output)
    print(f"Raw extracted: {len(symptoms)} concepts")
    
    # Filter by semantic type (Sign/Symptom, Mental/Behavioral)
    symptoms = filter_symptom_semantic_types(symptoms)
    print(f"After semantic filtering: {len(symptoms)} concepts")
    
    # Remove negated symptoms
    filtered_symptoms = []
    for symptom in symptoms:
        if not is_negated(cleaned_text, symptom['concept_name']):
            filtered_symptoms.append(symptom)
    
    print(f"After negation filtering: {len(filtered_symptoms)} concepts\n")
    
    print("Top 10 symptoms:")
    for symptom in filtered_symptoms[:10]:
        print(f"  - {symptom['concept_name']} (CUI: {symptom['cui']}, Score: {symptom['score']:.2f})")
