# Symptom Graph Construction from MIMIC Notes

This project extracts symptom concepts from MIMIC discharge summaries with MetaMapLite and builds a symptom co-occurrence graph for downstream analysis.

The current implementation covers:
- discharge note loading from MIMIC
- MetaMapLite-based concept extraction
- symptom-focused filtering and negation handling
- grouped note-level symptom datasets
- CUI-based symptom graph construction
- sequential and parallel end-to-end pipeline runs
- a separate interactive graph web app for browser-based exploration

## Repository Layout

```text
SML_implementation/
├── data/raw/discharge.csv
├── results/
│   └── final_symptom_graph_7820_notes/
├── graph_webapp/
├── scripts/
├── src/
├── .env.example
├── README.md
└── PHASE1_USAGE.md
```

## Current Pipeline Design

The working pipeline is:

1. Load discharge notes from `data/raw/discharge.csv`
2. Clean note text to remove administrative discharge-template noise
3. Run MetaMapLite
4. Parse MetaMap MMI output into concept name, CUI, score, semantic types, and matched text
5. Keep symptom-oriented semantic types
6. Apply score filtering
7. Apply Python-side negation filtering
8. Group symptoms by note
9. Build a co-occurrence graph using `CUI` as the node identity

### Current Recommended Settings

These settings gave the cleanest graph in the experiments on this branch:

- `--min-score 2.0`
- `--semantic-types sosy`
- keep Python negation enabled
- do not rely on MetaMap negation alone
- graph with `CUI` nodes
- `--min-node-frequency 2`
- `--min-edge-weight 2`

Why these defaults:
- `sosy` keeps the graph focused on sign/symptom concepts
- score filtering removes a large amount of weak MetaMap noise
- Python negation performed better than MetaMap-only negation on sampled notes
- CUI-based graph nodes avoid synonym duplication

## Environment Setup

Machine-specific MetaMap paths are stored in a local `.env` file so the repo does not hardcode any Mac or Windows paths.

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

You also need:
- Java 8+
- MetaMapLite installed somewhere on your machine
- the MetaMapLite `USAbase` index directory

### 2. Create `.env`

Copy `.env.example` to `.env` and set:

```env
METAMAP_BIN=/absolute/path/to/metamaplite.sh
METAMAP_INDEX_DIR=/absolute/path/to/USAbase
```

Examples:
- macOS/Linux: `METAMAP_BIN=/path/to/metamaplite.sh`
- Windows: `METAMAP_BIN=C:\path\to\metamaplite.bat`

## Core Source Files

### Configuration

- [`src/config.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/src/config.py)
  Loads `.env`, validates MetaMap paths, and exposes shared config helpers.

### Data Loading

- [`src/data/load_data.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/src/data/load_data.py)
  Loads discharge notes from `data/raw/discharge.csv`.

### Extraction

- [`src/extraction/extract_symptoms.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/src/extraction/extract_symptoms.py)
  Main extraction logic:
  - cleans discharge-template text
  - runs MetaMapLite
  - parses MetaMap output
  - filters by semantic type
  - extracts matched surface text
  - applies clause-aware negation checks

Important implementation details:
- discharge-template cleanup reduces false hits like `Discharge, body substance`
- negation checks use both `matched_text` and `concept_name`
- MetaMap `--usecontext` is supported but not used as the default cleanup strategy

### Graph Construction

- [`src/graph/build_graph.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/src/graph/build_graph.py)
  Builds a symptom co-occurrence graph from grouped note-level symptom data.

Graph design:
- node identity: `CUI`
- node label: human-readable concept name
- edge weight: number of notes where two symptom CUIs co-occur

Outputs:
- `symptom_edge_list.csv`
- `symptom_node_list.csv`
- optional PNG visualization

## Script Guide

### Recommended Scripts

- [`scripts/run_parallel_symptom_graph_pipeline.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/scripts/run_parallel_symptom_graph_pipeline.py)
  Main script for larger runs. Extracts symptoms in parallel, merges results, and rebuilds the graph.

- [`scripts/run_symptom_graph_pipeline.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/scripts/run_symptom_graph_pipeline.py)
  Sequential end-to-end pipeline. Good for smaller controlled experiments.

- [`scripts/test_batch_extract.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/scripts/test_batch_extract.py)
  Small-batch extractor that writes grouped and detailed CSV outputs.

- [`scripts/analyze_extracted_symptoms.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/scripts/analyze_extracted_symptoms.py)
  Audits extracted concepts, semantic types, scores, and graph density.

- [`scripts/export_graph_webapp_data.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/scripts/export_graph_webapp_data.py)
  Converts Python-generated graph CSVs into JSON for the interactive web app.

### Legacy / Debug-Oriented Scripts

- [`scripts/extract_symptoms.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/scripts/extract_symptoms.py)
  Single-note debugging helper.

- [`scripts/batch_extract_symptoms.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/scripts/batch_extract_symptoms.py)
  Older full-batch extraction path. Still available, but the pipeline scripts above are the recommended workflow now.

## Sequential Pipeline

Run a full extraction + graph build in one command:

```bash
python scripts/run_symptom_graph_pipeline.py \
  --nrows 100 \
  --min-score 2.0 \
  --semantic-types sosy \
  --skip-visualization
```

Useful options:
- `--nrows`
- `--min-score`
- `--semantic-types`
- `--use-metamap-negation`
- `--skip-python-negation`
- `--min-node-frequency`
- `--min-edge-weight`
- `--skip-visualization`

Outputs are written under:

```text
results/pipeline_runs/<run_name>/
├── symptoms_extract.csv
├── symptoms_extract_detailed.csv
└── graph/
    ├── symptom_edge_list.csv
    ├── symptom_node_list.csv
    └── symptom_graph_top_nodes.png
```

## Parallel Pipeline

For longer runs, use the parallel pipeline:

```bash
python -u scripts/run_parallel_symptom_graph_pipeline.py \
  --nrows 6000 \
  --max-workers 2 \
  --min-score 2.0 \
  --semantic-types sosy \
  --run-name overnight_6k_w2 \
  --skip-visualization
```

### Why parallel execution uses threads

The script uses `ThreadPoolExecutor`, not `ProcessPoolExecutor`.

That is intentional:
- each task spends most of its time waiting on an external MetaMapLite subprocess
- thread orchestration still gives concurrent note extraction here
- process-pool setup was less reliable in the development environment

### Parallel Safety

Each submitted task processes exactly one note, so the same note is not intentionally scheduled to multiple workers in the same run.

### Important `--nrows` behavior

`--nrows` means:
- load the first `nrows` notes from `data/raw/discharge.csv`

It does **not** mean:
- process `nrows` new notes after a resume

So if you already covered the first `8000` raw notes and want the next `6000`, run with:

```bash
--nrows 14000
```

### Resume Support

The parallel pipeline supports resuming an existing run:

```bash
python -u scripts/run_parallel_symptom_graph_pipeline.py \
  --nrows 14000 \
  --max-workers 4 \
  --min-score 2.0 \
  --semantic-types sosy \
  --resume-run overnight_6k_w2 \
  --skip-visualization
```

Resume behavior:
- loads the existing run folder
- reads the processed note tracker
- skips already processed raw note IDs
- appends only newly eligible notes from the current `--nrows` prefix
- rebuilds the merged CSVs and graph

Run folder layout:

```text
results/pipeline_runs/parallel/<run_name>/
├── symptoms_extract.csv
├── symptoms_extract_detailed.csv
├── processed_note_ids.json
└── graph/
    ├── symptom_edge_list.csv
    ├── symptom_node_list.csv
    └── symptom_graph_top_nodes.png
```

## Output Files

### Grouped Note-Level Output

`symptoms_extract.csv` or the renamed final artifact `symptom_notes_grouped.csv`

Columns:
- `note_id`
- `subject_id`
- `symptoms`
- `cui`

Each row is one note with aligned symptom-name and CUI lists.

### Detailed Mention-Level Output

`symptoms_extract_detailed.csv` or the renamed final artifact `symptom_mentions_detailed.csv`

Columns:
- `subject_id`
- `note_id`
- `concept_name`
- `cui`
- `score`
- `semantic_types`

### Graph Output

`symptom_edge_list.csv`
- `source_cui`
- `target_cui`
- `weight`
- `source_label`
- `target_label`

`symptom_node_list.csv`
- `cui`
- `label`
- `note_frequency`
- `weighted_degree`

## Interactive Web App

The repo now includes a separate browser-based graph explorer in:

- [`graph_webapp/README.md`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/graph_webapp/README.md)

Stack:
- React
- TypeScript
- Vite
- Cytoscape.js
- `cytoscape-fcose` for force-directed layout

Design principle:
- Python builds and exports the graph
- the web app loads the exported graph JSON
- JavaScript handles interaction, filtering, layout, and inspection

This keeps one source of truth for graph construction and also makes the UI a good future home for RWR result exploration.

## Current Final Artifact in This Branch

The cleaned branch currently keeps one final result snapshot:

- [`symptom_notes_grouped.csv`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/results/final_symptom_graph_7820_notes/symptom_notes_grouped.csv)
- [`symptom_mentions_detailed.csv`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/results/final_symptom_graph_7820_notes/symptom_mentions_detailed.csv)
- [`processed_note_ids_tracker.json`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/results/final_symptom_graph_7820_notes/processed_note_ids_tracker.json)
- [`symptom_edge_list.csv`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/results/final_symptom_graph_7820_notes/graph/symptom_edge_list.csv)
- [`symptom_node_list.csv`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/results/final_symptom_graph_7820_notes/graph/symptom_node_list.csv)

This snapshot corresponds to a merged run over `7820` notes.

## Practical Commands

### Quick extraction test

```bash
python scripts/test_batch_extract.py --nrows 5 --min-score 2.0 --semantic-types sosy
```

### Audit extraction quality

```bash
python scripts/analyze_extracted_symptoms.py \
  --input results/symptoms_extract.csv \
  --detailed-input results/symptoms_extract_detailed.csv
```

### Sequential baseline experiment

```bash
python scripts/run_symptom_graph_pipeline.py \
  --nrows 200 \
  --min-score 2.0 \
  --semantic-types sosy \
  --min-node-frequency 2 \
  --min-edge-weight 2 \
  --skip-visualization
```

### Parallel overnight run

```bash
caffeinate python -u scripts/run_parallel_symptom_graph_pipeline.py \
  --nrows 6000 \
  --max-workers 2 \
  --min-score 2.0 \
  --semantic-types sosy \
  --run-name overnight_6k_w2 \
  --skip-visualization
```

## Known Quality Notes

Current extraction quality is much better than the initial version, but not perfect.

Improvements already made:
- removal of administrative discharge-template text
- symptom-only semantic filtering as the recommended default
- score-based filtering
- clause-aware Python negation using matched surface text
- CUI-based graph construction

Known remaining issues:
- some residual false positives can still survive at larger scale
- `Exanthema` may still include both real rash mentions and some missed negated mentions
- visualization can be skipped in environments where Matplotlib font caching is unreliable

## Troubleshooting

### Missing `.env` variables

If you see missing environment variable errors:
- copy `.env.example` to `.env`
- set `METAMAP_BIN`
- set `METAMAP_INDEX_DIR`

### MetaMap executable not found

Check that:
- `METAMAP_BIN` points to `metamaplite.sh` on macOS/Linux or `metamaplite.bat` on Windows
- `METAMAP_INDEX_DIR` points to the `USAbase` directory

### No output appears during a long run

Use unbuffered Python:

```bash
python -u scripts/run_parallel_symptom_graph_pipeline.py ...
```

### Laptop heating during parallel runs

Reduce:
- `--max-workers`
- `--nrows`

For a lightweight overnight run on a fanless laptop, `2` workers is a safer starting point than `4`.

## Status of Later Phases

Placeholders exist for:
- [`src/models/node2vec_model.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/src/models/node2vec_model.py)
- [`src/models/rwr.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/src/models/rwr.py)
- [`src/evaluation/metrics.py`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/src/evaluation/metrics.py)

These are not the active focus yet. The implemented work in this branch is the extraction and graph-construction pipeline described above.
