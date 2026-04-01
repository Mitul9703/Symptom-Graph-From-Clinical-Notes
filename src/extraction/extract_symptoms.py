import os
import subprocess

from pathlib import Path

METAMAP_PATH = os.getenv("METAMAP_PATH")
INDEX_PATH = os.getenv("METAMAP_INDEX_PATH")


def clean_clinical_text(text: str) -> str:
    """
    Remove template fields and non-clinical metadata from discharge notes.
    Keeps only the clinically relevant narrative sections.
    """
    # Remove common header fields (Name, Unit No, Admission Date, etc.)
    lines = text.split('\n')
    cleaned_lines = []
    
    for line in lines:
        # Skip lines that are mostly metadata templates
        if any(x in line.lower() for x in [
            'name:', 'unit no:', 'admission date:', 'discharge date:',
            'date of birth:', 'sex:', 'service:', 'allergies:',
            'attending:', 'no known allergies'
        ]):
            continue
        cleaned_lines.append(line)
    
    return '\n'.join(cleaned_lines).strip()


def run_metamap(text: str) -> str:
    if not METAMAP_PATH or not INDEX_PATH:
        raise ValueError("MetaMap paths not set. Please set environment variables.")
    
    # Clean the text before processing
    text = clean_clinical_text(text)
    
    metamap_path = Path(METAMAP_PATH)
    metamap_dir = metamap_path.parent

    command = [
        str(metamap_path),
        "--pipe",
        f"--indexdir={INDEX_PATH}",
    ]

    result = subprocess.run(
        command,
        input=text,
        text=True,
        capture_output=True,
        cwd=str(metamap_dir),
        shell=True
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    return result.stdout


def extract_symptoms(metamap_output: str) -> list[dict]:
    """
    Parse MetaMap output and extract medical concepts (symptoms/diagnoses).
    
    MetaMap output format (pipe-delimited):
    DocumentID|MMI|Score|ConceptName|CUIID|SemanticTypes|MatchInfo|...
    
    Args:
        metamap_output: Raw output from MetaMapLite
        
    Returns:
        List of dicts with extracted concept information
    """
    symptoms = []
    
    for line in metamap_output.strip().split('\n'):
        if not line or '|MMI|' not in line:
            continue
            
        parts = line.split('|')
        if len(parts) < 5:
            continue
        
        try:
            concept_info = {
                'concept_name': parts[3],
                'cui': parts[4],
                'score': float(parts[2]),
                'semantic_types': parts[5] if len(parts) > 5 else None,
            }
            symptoms.append(concept_info)
        except (ValueError, IndexError):
            continue
    
    # Sort by score (confidence) descending
    symptoms.sort(key=lambda x: x['score'], reverse=True)
    
    return symptoms

"""Test the MetaMap function with a sample text."""
if __name__ == "__main__":
    from src.data.load_data import load_discharge_notes

    df = load_discharge_notes(nrows=1)
    note_text = df.loc[0, "text"]

    print("=" * 80)
    print("INPUT TEXT:")
    print("=" * 80)
    print(note_text[:2000])
    print("\n" + "=" * 80)
    print("EXTRACTED SYMPTOMS:")
    print("=" * 80)
    
    raw_output = run_metamap(note_text[:2000])
    
    symptoms = extract_symptoms(raw_output)
    print(f"\nExtracted {len(symptoms)} symptoms:")
    for symptom in symptoms[:10]:  # Show top 10
        print(f"  - {symptom['concept_name']} (CUI: {symptom['cui']}, Score: {symptom['score']:.2f})")