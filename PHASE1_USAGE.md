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

3. **Install MetaMapLite anywhere on your machine**
   - The project does not require a fixed folder layout
   - You only need:
     - the MetaMapLite executable
     - the `USAbase` index directory

4. **Create a local `.env` file in the project root**
   - Copy `.env.example` to `.env`
   - Set:
     - `METAMAP_BIN` to your local MetaMapLite executable
     - `METAMAP_INDEX_DIR` to your local `USAbase` directory

5. **That's it!**
   - Paths stay local to each developer
   - No hardcoded machine-specific paths in the code
   - Works across macOS, Linux, and Windows

## Quick Start

**1. Create your local config (one-time):**
```powershell
# Copy .env.example to .env and fill in your local MetaMap paths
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

**4. Run the extraction + graph pipeline together:**
```powershell
python scripts/run_symptom_graph_pipeline.py --nrows 100 --min-score 2.0
```
Output:
- `results/pipeline_runs/<run_name>/symptoms_extract.csv`
- `results/pipeline_runs/<run_name>/symptoms_extract_detailed.csv`
- `results/pipeline_runs/<run_name>/graph/`

To run with only symptom semantic types:
```powershell
python scripts/run_symptom_graph_pipeline.py --nrows 100 --min-score 2.0 --semantic-types sosy
```

## Scripts

All scripts load MetaMapLite paths from the project `.env` file.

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

### 4. End-to-End Extraction + Graph Pipeline
```powershell
python scripts/run_symptom_graph_pipeline.py --nrows 100 --min-score 2.0
```
- Runs note extraction and graph construction in one command
- Writes outputs into a dedicated run folder under `results/pipeline_runs/`
- Uses configurable score, node-frequency, and edge-weight thresholds
- **Use for:** repeatable graph experiments on larger note subsets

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
Pass semantic types at the command line:

```powershell
python scripts/test_batch_extract.py --semantic-types sosy
python scripts/run_symptom_graph_pipeline.py --semantic-types sosy menp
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

**Error: "Missing required environment variable"**
- Copy `.env.example` to `.env`
- Set `METAMAP_BIN` and `METAMAP_INDEX_DIR`

**Error: "MetaMap executable not found" or "MetaMap index directory not found"**
- Verify the paths in `.env` are correct for your machine
- On macOS/Linux, `METAMAP_BIN` should usually point to `metamaplite.sh`
- On Windows, `METAMAP_BIN` should usually point to `metamaplite.bat`

**Error: "FileNotFoundError: Could not find file: data/raw/discharge.csv"**
- Make sure MIMIC-IV discharge.csv is in the `data/raw/` directory
- Ensure you're running scripts from the project root

**Error: MetaMap command not found or won't execute**
- On Windows: Verify `METAMAP_BIN` points to `metamaplite.bat`
- On Linux/Mac: Verify `METAMAP_BIN` points to `metamaplite.sh` and has execute permissions:
  ```bash
  chmod +x /path/to/metamaplite.sh
  ```
- Ensure Java is installed and accessible

**Script is very slow**
- MetaMapLite processing is inherently slow (~1-2 seconds per note)
- Test with `python scripts/test_batch_extract.py` (processes 5 notes) before running full batch
- Full batch can take several hours depending on number of notes
