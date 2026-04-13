import os
import subprocess
import re

from pathlib import Path
from src.config import get_metamap_paths


def clean_clinical_text(text: str) -> str:
    """
    Remove template fields and non-clinical metadata from discharge notes.
    Keeps only the clinically relevant narrative sections.
    """
    administrative_line_patterns = [
        r'^\s*discharge\s+date\s*:',
        r'^\s*discharge\s+physical\s+exam\s*:?',
        r'^\s*discharge\s+exam\s*:?',
        r'^\s*discharge\s+labs?\s*:?',
        r'^\s*discharge\s+medications?\s*:?',
        r'^\s*discharge\s+disposition\s*:?',
        r'^\s*discharge\s+diagnosis\s*:?',
        r'^\s*discharge\s+condition\s*:?',
        r'^\s*discharge\s+instructions?\s*:?',
        r'^\s*discharge\s+planning\s*:?',
        r'^\s*followup\s+instructions?\s*:?',
    ]

    # Remove common header fields (Name, Unit No, Admission Date, etc.)
    lines = text.split('\n')
    cleaned_lines = []
    
    for line in lines:
        lower_line = line.lower()

        # Skip lines that are mostly metadata templates
        if any(x in lower_line for x in [
            'name:', 'unit no:', 'admission date:', 'discharge date:',
            'date of birth:', 'sex:', 'service:', 'allergies:',
            'attending:', 'no known allergies'
        ]):
            continue

        if any(re.search(pattern, lower_line) for pattern in administrative_line_patterns):
            continue

        cleaned_lines.append(line)

    cleaned_text = '\n'.join(cleaned_lines).strip()

    # Remove common administrative discharge phrasing that can be misread as bodily discharge.
    cleaned_text = re.sub(r'\bday of discharge\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bprior to discharge\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bupon discharge\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bat discharge\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\b(discharge|discharged)\s+(home|to home|to rehab|to rehabilitation|to snf)\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bdischarge weight\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bdischarge creatinine\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bdischarge medications?\b', ' ', cleaned_text, flags=re.IGNORECASE)

    return cleaned_text


def run_metamap(
    text: str,
    use_context_negation: bool = False,
    timeout_seconds: float | None = None,
) -> str:
    metamap_path, index_path = get_metamap_paths()

    # Clean the text before processing
    text = clean_clinical_text(text)

    metamap_dir = metamap_path.parent

    command = [
        str(metamap_path),
        "--pipe",
        f"--indexdir={index_path}",
    ]
    if use_context_negation:
        command.append("--usecontext")

    result = subprocess.run(
        command,
        input=text,
        text=True,
        capture_output=True,
        cwd=str(metamap_dir),
        shell=False,
        timeout=timeout_seconds,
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
            trigger_info = parts[6] if len(parts) > 6 else ""
            concept_info = {
                'concept_name': parts[3],
                'cui': parts[4],
                'score': float(parts[2]),
                'semantic_types': parts[5] if len(parts) > 5 else None,
                'trigger_info': trigger_info,
                'matched_text': extract_matched_text(trigger_info),
            }
            symptoms.append(concept_info)
        except (ValueError, IndexError):
            continue
    
    # Sort by score (confidence) descending
    symptoms.sort(key=lambda x: x['score'], reverse=True)
    
    return symptoms


def extract_matched_text(trigger_info: str) -> str | None:
    """
    Extract the surface text MetaMap matched from the trigger info field.
    """
    if not trigger_info:
        return None

    quoted_parts = re.findall(r'"([^"]+)"', trigger_info)
    if not quoted_parts:
        return None

    # Trigger info often contains both concept label and matched text.
    # The final quoted segment is usually the literal surface form from the note.
    return quoted_parts[-1].strip() or None


def is_negated(text: str, concept_texts: str | list[str], context_window: int = 30) -> bool:
    """
    Check if a concept mention is negated based on negation markers in surrounding text.
    
    Args:
        text: Full clinical text
        concept_texts: One concept text or a list of candidate mention texts to check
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
    clause_break_pattern = re.compile(
        r'(?:[.;\n]|\bbut\b|\bhowever\b|\balthough\b|\byet\b|\bexcept\b)',
        re.IGNORECASE,
    )
    
    if isinstance(concept_texts, str):
        candidate_texts = [concept_texts]
    else:
        candidate_texts = concept_texts

    for concept_text in candidate_texts:
        if not concept_text:
            continue

        pattern = re.escape(concept_text)
        matches = list(re.finditer(pattern, text, re.IGNORECASE))

        for match in matches:
            start_pos = max(0, match.start() - context_window * 6)  # ~6 chars per word
            context_before = text[start_pos:match.start()].lower()
            local_context = clause_break_pattern.split(context_before)[-1]

            for marker in negation_markers:
                if re.search(marker, local_context):
                    return True
    
    return False


def get_negation_candidates(symptom: dict) -> list[str]:
    """
    Return candidate strings that might appear in the note for negation checking.
    """
    candidates = []
    for key in ["matched_text", "concept_name"]:
        value = symptom.get(key)
        if value and value not in candidates:
            candidates.append(value)
    return candidates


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


def normalize_semantic_types(semantic_types: list[str] | None) -> list[str]:
    """
    Normalize semantic type inputs so callers can pass either `sosy` or `[sosy]`.
    """
    if semantic_types is None:
        return ['[sosy]', '[menp]']

    normalized = []
    for semantic_type in semantic_types:
        cleaned = semantic_type.strip()
        if not cleaned:
            continue
        if not cleaned.startswith("["):
            cleaned = f"[{cleaned}]"
        normalized.append(cleaned.lower())

    return normalized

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
