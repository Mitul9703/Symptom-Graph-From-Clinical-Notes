# Phase 1: Symptom Extraction from Clinical Notes

## Overview
Phase 1 extracts medical symptoms from MIMIC-IV discharge notes using MetaMapLite and saves them to a structured CSV dataset for Phase 2 graph construction.

## Setup

### Prerequisites
- Python 3.8+
- Java Development Kit (JDK) 8 or higher (required for MetaMapLite)
- MIMIC-IV discharge notes in: `data/raw/discharge.csv`

### Installation (One-time setup per developer)

1. **Install Java (if not already installed):**
   
   **Windows:** Download from https://www.oracle.com/java/technologies/downloads/
   
   **Linux:**
   ```bash
   sudo apt-get install default-jdk
   ```
   
   **Mac:**
   ```bash
   brew install openjdk
   ```
   
   Verify: `java -version`

2. **Install Python dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Create the software folder structure:**
   ```
   sml-proj/
   └── software_folder/
       └── metamap/
           └── public_mm_lite/    # Extract MetaMap here
               ├── metamaplite.bat (Windows) or metamaplite (Linux/Mac)
               ├── data/
               └── ...
   ```

4. **Place MetaMapLite:**
   - Download MetaMapLite (public_mm_lite)
   - Extract it to: `software_folder/metamap/public_mm_lite/`
   - Ensure UMLS index is included: `software_folder/metamap/public_mm_lite/data/ivf/2022AA/USAbase/`

5. **That's it!** 
   - No environment variables to set
   - Scripts automatically find MetaMap using relative paths
   - Works for all team members with their own local setup

## Quick Start

**1. Set up the software folder (one-time):**
```powershell
# Create  a folder named software_folder in root and extract MetaMap here:
# software_folder/metamap/public_mm_lite/
```

**2. Test that everything works (processes 5 notes):**
```powershell
python scripts/test_batch_extract.py
```
Output: `results/symptoms_extract.csv`

**3. Process all discharge notes:**
```powershell
python scripts/batch_extract_symptoms.py
```
Output: `results/extracted_symptoms.csv`

## Scripts

All scripts automatically find MetaMapLite using relative paths - **no environment variables needed!**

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
- Quick test of the full pipeline
- Creates `results/symptoms_extract.csv` (overwritten each run)
- Displays grouped output: symptoms and CUIs per note
- **Use for:** verify setup before running full batch

### 3. Full Batch Processing (All notes)
```powershell
python scripts/batch_extract_symptoms.py
```
- Processes ALL discharge notes
- Saves to: `results/extracted_symptoms.csv`
- **Runtime:** Several hours (MetaMapLite is slow)

## Output Format

### CSV Files

**`results/symptoms_extract.csv`** (from test_batch_extract.py - temporary, overwrites each run)

| Column | Description |
|--------|-------------|
| `note_id` | Unique discharge note identifier |
| `subject_id` | Patient identifier from discharge.csv |
| `symptoms` | List of symptom concept names for this note |
| `cui` | List of corresponding UMLS Concept Unique Identifiers |

Example:
```
note_id,subject_id,symptoms,cui
10000032-DS-21,10000032,"['Pain', 'Dyspnea', 'Wheezing', 'Abdominal Pain']","['C0030193', 'C0013404', 'C0043144', 'C0000737']"
10000032-DS-22,10000032,"['Pain', 'Wheezing', 'Dyspnea', 'Abdominal Pain']","['C0030193', 'C0043144', 'C0013404', 'C0000737']"
```

**`results/extracted_symptoms.csv`** (from batch_extract_symptoms.py - final output with all notes)

- Same format as above but contains all discharge notes
- Output shows one row per note with all extracted symptoms grouped as lists

### CSV Format Details
- **symptoms column:** Python list format containing concept names
- **cui column:** Python list format containing UMLS identifiers
- Each symptom is paired with its corresponding CUI (same index)
- Lists maintain order: symptoms[0] corresponds to cui[0], symptoms[1] to cui[1], etc.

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

**Error: "FileNotFoundError: The directory name is invalid"**
- Verify `software_folder/metamap/public_mm_lite/` exists in the project root
- Check that `data/ivf/2022AA/USAbase/` UMLS index is present
- Ensure you're running scripts from the project root directory

**Error: "FileNotFoundError: Could not find file: data/raw/discharge.csv"**
- Make sure MIMIC-IV discharge.csv is in the `data/raw/` directory
- Ensure you're running scripts from the project root

**Error: MetaMap command not found or won't execute**
- On Windows: Verify `metamaplite.bat` exists in `software_folder/metamap/public_mm_lite/`
- On Linux/Mac: Verify `metamaplite` executable exists and has execute permissions: 
  ```bash
  chmod +x software_folder/metamap/public_mm_lite/metamaplite
  ```
- Ensure Java is installed and accessible

**Script is very slow**
- MetaMapLite processing is inherently slow (~1-2 seconds per note)
- Test with `python scripts/test_batch_extract.py` (processes 5 notes) before running full batch
- Full batch can take several hours depending on number of notes
