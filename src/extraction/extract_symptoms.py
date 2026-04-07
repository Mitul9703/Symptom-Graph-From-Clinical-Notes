import os
import subprocess
import re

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
        shell=False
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


def is_negated(text: str, concept_text: str, context_window: int = 30) -> bool:
    """
    Check if a concept mention is negated based on negation markers in surrounding text.
    
    Args:
        text: Full clinical text
        concept_text: The concept text to check
        context_window: Number of words before concept to check for negation markers
        
    Returns:
        True if concept appears to be negated, False otherwise
    """
    negation_markers = [
        r'\bdenies\b',
        r'\bno\b',
        r'\bnot\b',
        r'\brules? out\b',
        r'\bnegative for\b',
        r'\bwithout\b',
        r'\bfree of\b',
        r'\babsent\b',
    ]
    
    # Find the concept in text (case-insensitive)
    pattern = re.escape(concept_text)
    matches = list(re.finditer(pattern, text, re.IGNORECASE))
    
    if not matches:
        return False
    
    # Check the first match
    match = matches[0]
    start_pos = max(0, match.start() - context_window * 6)  # ~6 chars per word
    context_before = text[start_pos:match.start()].lower()
    
    # Check if any negation marker appears in the context before the concept
    for marker in negation_markers:
        if re.search(marker, context_before):
            return True
    
    return False


def filter_symptom_semantic_types(symptoms: list[dict], 
                                  allowed_types: list[str] = None) -> list[dict]:
    """
    Filter symptoms to keep only specified semantic types.
    
    Args:
        symptoms: List of symptom dicts with 'semantic_types' field
        allowed_types: List of semantic type codes to keep (e.g., ['[sosy]', '[menp]'])
                      If None, keeps all Sign/Symptom and Mental/Behavioral types
        
    Returns:
        Filtered list of symptoms
    """
    if allowed_types is None:
        # Default: keep Sign or Symptom [sosy] and Mental or Behavioral [menp]
        allowed_types = ['[sosy]', '[menp]']
    
    filtered = []
    for symptom in symptoms:
        sem_types = symptom.get('semantic_types', '')
        if not sem_types:
            continue
        
        # Check if any allowed type is in the semantic types string
        if any(sem_type in sem_types for sem_type in allowed_types):
            filtered.append(symptom)
    
    return filtered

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