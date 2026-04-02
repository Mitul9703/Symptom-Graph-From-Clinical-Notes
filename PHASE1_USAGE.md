# Phase 1: Symptom Extraction from Clinical Notes

## Overview
Phase 1 extracts medical symptoms from MIMIC-IV discharge notes using MetaMapLite and saves them to a structured CSV dataset for Phase 2 graph construction.

## Setup

### Prerequisites
- MetaMapLite installed and working
- UMLS index accessible
- MIMIC-IV discharge notes in: `data/raw/discharge.csv`

### Environment Variables (Required)
**You MUST set these before running any script:**

```powershell
$env:METAMAP_PATH="<path-to-metamaplite-executable>"
$env:METAMAP_INDEX_PATH="<path-to-umls-index>"
```

**Example (Windows):**
```powershell
$env:METAMAP_PATH="C:\tools\metamap\public_mm_lite\metamaplite.bat"
$env:METAMAP_INDEX_PATH="C:\tools\metamap\public_mm_lite\data\ivf\2022AA\USAbase"
python scripts/extract_symptoms.py
```

**Example (Linux/Mac):**
```bash
export METAMAP_PATH="/usr/local/metamap/public_mm_lite/metamaplite"
export METAMAP_INDEX_PATH="/usr/local/metamap/public_mm_lite/data/ivf\2022AA\USAbase"
python scripts/extract_symptoms.py
```

## Scripts

### 1. Single Note Extraction (Testing)
```powershell
python scripts/extract_symptoms.py
```
- Extracts symptoms from first discharge note
- Shows: cleaned text, raw extraction, filtered results
- **Use for:** verifying extraction logic works

### 2. Batch Test (5 notes)
```powershell
python scripts/test_batch_extract.py
```
- Processes 5 notes to verify batch pipeline
- Fast (few minutes)
- **Use for:** before running full batch extraction

### 3. Full Batch Processing (All notes)
```powershell
python scripts/batch_extract_symptoms.py
```
- Processes ALL discharge notes from MIMIC-IV
- Saves to: `results/extracted_symptoms.csv`
- **Runtime:** Several hours (MetaMapLite is slow)
- **Use for:** Phase 1 completion

## Output Format

CSV file: `results/extracted_symptoms.csv`

| Column | Description |
|--------|-------------|
| `note_id` | Unique discharge note identifier |
| `concept_name` | Standardized medical concept (e.g., "Pain") |
| `cui` | UMLS Concept Unique Identifier (e.g., "C0030193") |
| `score` | MetaMapLite confidence score (higher = more confident) |
| `semantic_types` | Semantic category: [sosy] = Sign/Symptom, [menp] = Mental/Behavioral |

Example first few rows:
```
note_id,concept_name,cui,score,semantic_types
10000032-DS-21,Pain,C0030193,16.58,[sosy]
10000032-DS-21,Dyspnea,C0013404,16.11,[sosy]
10000032-DS-21,Wheezing,C0043144,10.13,[sosy]
```

## Filtering Applied

1. **Text Cleaning:** Removes template/metadata headers (Name, DOB, Unit No, Admission Date, etc.)
2. **Semantic Filtering:** Keeps only [sosy] (Sign/Symptom) and [menp] (Mental/Behavioral) types
3. **Negation Detection:** Removes denied/negated symptoms (e.g., "denies fever" is filtered out)

**Example filtering stats:** 
- Raw concepts extracted: 147
- After semantic type filtering: 8
- After negation filtering: 4
- Sample: 5 notes → 73 final symptoms

## Customization

### Test on different number of notes
Edit scripts to change the `nrows` parameter:

```python
# In test_batch_extract.py:
df = load_discharge_notes(nrows=50)  # Test on 50 notes instead of 5

# In batch_extract_symptoms.py, add nrows to process subset:
df = load_discharge_notes(nrows=1000)  # Process first 1000 notes instead of all
```

### Change semantic type filtering
Edit `src/extraction/extract_symptoms.py`, function `filter_symptom_semantic_types()`:

```python
# Default keeps [sosy] and [menp], change to:
allowed_types = ['[sosy]']  # Only symptoms, not mental/behavioral
allowed_types = ['[diap]', '[dsyn]']  # Add diagnostic procedures and diseases
```

## Core Functions

In `src/extraction/extract_symptoms.py`:

- `run_metamap(text)` - Extract concepts using MetaMapLite
- `extract_symptoms(metamap_output)` - Parse MetaMap output
- `is_negated(text, concept)` - Detect if symptom is negated
- `filter_symptom_semantic_types(symptoms)` - Filter by semantic type
- `clean_clinical_text(text)` - Remove metadata headers

## Next Phase
Phase 2 will use `results/extracted_symptoms.csv` to:
- Build weighted symptom co-occurrence graph
- Apply Node2Vec embeddings for clustering
- Implement Random Walk with Restart (RWR) for symptom expansion
- Evaluate cluster quality and expansion results

## Troubleshooting

**Error: "MetaMap paths not set"**
- Make sure you set METAMAP_PATH and METAMAP_INDEX_PATH before running the script
- Check the examples in the Setup section above

**Error: "FileNotFoundError: Could not find file: data/raw/discharge.csv"**
- Ensure MIMIC-IV discharge.csv is in the data/raw/ directory

**Script is very slow**
- MetaMapLite processing is inherently slow (~1-2 seconds per note)
- Use test_batch_extract.py to estimate runtime before running full batch
