import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "colab_assets" / "colab_parallel_symptom_pipeline.ipynb"


def markdown_cell(text: str) -> dict:
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": text.strip("\n").splitlines(keepends=True),
    }


def code_cell(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.strip("\n").splitlines(keepends=True),
    }


def build_notebook() -> dict:
    cells = [
        markdown_cell(
            """
# Parallel Symptom Extraction Pipeline for Colab

This notebook is self-contained and does **not** require cloning the repo.

It does the following:
- mounts Google Drive
- extracts `note/discharge.csv.gz` from a Drive zip into the Colab runtime
- loads one teammate-specific note-ID split CSV
- runs parallel MetaMap-based symptom extraction
- applies the same curated symptom filtering used in the local project
- saves grouped note-wise and detailed mention-wise outputs back to Drive
- optionally builds graph CSV outputs

Each teammate should use the same notebook and only change the configuration cell.
"""
        ),
        code_cell(
            """
!pip -q install pandas numpy tqdm networkx matplotlib
"""
        ),
        code_cell(
            """
from google.colab import drive
from pathlib import Path

drive.mount('/content/drive')

# ==============================
# Colab Configuration
# ==============================

# Placeholder: update these paths for your Drive layout.
DRIVE_ZIP_PATH = Path('/content/drive/MyDrive/REPLACE_ME/mimic_note_archive.zip')
METAMAP_BIN = Path('/content/drive/MyDrive/REPLACE_ME/public_mm_lite_3.6.2rc8_binaryonly/metamaplite.sh')
METAMAP_INDEX_DIR = Path('/content/drive/MyDrive/REPLACE_ME/public_mm_lite_usabase_2022aa/data/ivf/2022AA/USAbase')
SPLIT_CSV_PATH = Path('/content/drive/MyDrive/REPLACE_ME/team_split_1_30k_note_ids.csv')
OUTPUT_DIR = Path('/content/drive/MyDrive/REPLACE_ME/colab_runs/team1_split1_30k')

# Extraction settings
MAX_WORKERS = 4
MIN_SCORE = 2.0
SEMANTIC_TYPES = ['sosy']
USE_METAMAP_NEGATION = False
SKIP_PYTHON_NEGATION = False
MIN_NODE_FREQUENCY = 2
MIN_EDGE_WEIGHT = 2
BUILD_GRAPH = False
MAX_VISUALIZE_NODES = 30

RUNTIME_DATA_DIR = Path('/content/mimic_runtime')
RUNTIME_DATA_DIR.mkdir(parents=True, exist_ok=True)
RUNTIME_GZ_PATH = RUNTIME_DATA_DIR / 'discharge.csv.gz'

print('Configuration loaded.')
print('ZIP:', DRIVE_ZIP_PATH)
print('MetaMap binary:', METAMAP_BIN)
print('MetaMap index:', METAMAP_INDEX_DIR)
print('Split CSV:', SPLIT_CSV_PATH)
print('Output dir:', OUTPUT_DIR)
"""
        ),
        code_cell(
            r"""
import shutil
import zipfile

if not DRIVE_ZIP_PATH.exists():
    raise FileNotFoundError(f'MIMIC zip not found: {DRIVE_ZIP_PATH}')

if not METAMAP_BIN.exists():
    raise FileNotFoundError(f'MetaMap binary not found: {METAMAP_BIN}')

if not METAMAP_INDEX_DIR.exists():
    raise FileNotFoundError(f'MetaMap index dir not found: {METAMAP_INDEX_DIR}')

if not SPLIT_CSV_PATH.exists():
    raise FileNotFoundError(f'Split CSV not found: {SPLIT_CSV_PATH}')

with zipfile.ZipFile(DRIVE_ZIP_PATH, 'r') as zf:
    member_name = None
    for name in zf.namelist():
        normalized = name.replace('\\', '/')
        if normalized.endswith('note/discharge.csv.gz') or normalized.endswith('/discharge.csv.gz'):
            member_name = name
            break

    if member_name is None:
        raise FileNotFoundError('Could not find note/discharge.csv.gz inside the zip archive.')

    with zf.open(member_name) as src, open(RUNTIME_GZ_PATH, 'wb') as dst:
        shutil.copyfileobj(src, dst)

print('Extracted to runtime:', RUNTIME_GZ_PATH)
print('Runtime file size (bytes):', RUNTIME_GZ_PATH.stat().st_size)
"""
        ),
        code_cell(
            r"""
import ast
import json
import os
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import combinations

import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

os.environ.setdefault('MPLCONFIGDIR', '/tmp/mpl')

EXCLUDED_SYMPTOM_CUIS = {
    'C2926602': 'Administrative discharge artifact rather than bodily discharge symptom.',
    'C1457887': 'Umbrella bucket concept rather than a specific symptom.',
    'C0037088': 'Umbrella bucket concept rather than a specific symptom.',
    'C0037090': 'Umbrella bucket concept rather than a specific symptom.',
    'C0235031': 'Umbrella neurologic bucket rather than a specific symptom.',
    'C0751378': 'Umbrella neurologic bucket rather than a specific symptom.',
    'C0574785': 'Umbrella urinary bucket rather than a specific symptom.',
    'C3494358': 'Umbrella prodromal bucket rather than a specific symptom.',
    'C0525041': 'Broad manifestation bucket rather than a specific symptom.',
    'C0221423': 'Generic finding concept, not a specific symptom.',
    'C0577573': 'Generic body-region finding, not a symptom.',
    'C2106654': 'History statement rather than an active symptom.',
    'C5238761': 'Disease-specific pseudo-symptom concept.',
    'C5238862': 'Disease-specific pseudo-symptom concept.',
    'C3160897': 'Etiology-specific diagnosis label rather than generic symptom node.',
    'C0020450': 'Diagnosis label rather than reusable symptom node.',
    'C0520904': 'Procedure-specific concept rather than generic symptom node.',
    'C0030201': 'Procedure-specific concept rather than generic symptom node.',
    'C1619712': 'Procedure-specific concept rather than generic symptom node.',
    'C5544465': 'Diagnosis label rather than reusable symptom node.',
}


def parse_list_column(value):
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if pd.isna(value):
        return []
    return ast.literal_eval(value)


def normalize_semantic_types(semantic_types):
    if semantic_types is None:
        return ['[sosy]', '[menp]']
    normalized = []
    for semantic_type in semantic_types:
        cleaned = semantic_type.strip()
        if not cleaned:
            continue
        if not cleaned.startswith('['):
            cleaned = f'[{cleaned}]'
        normalized.append(cleaned.lower())
    return normalized


def is_curated_symptom_allowed(cui):
    return bool(cui) and cui not in EXCLUDED_SYMPTOM_CUIS


def filter_extracted_symptoms(symptoms):
    return [symptom for symptom in symptoms if is_curated_symptom_allowed(symptom.get('cui'))]


def clean_clinical_text(text: str) -> str:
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

    lines = text.split('\n')
    cleaned_lines = []
    for line in lines:
        lower_line = line.lower()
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
    cleaned_text = re.sub(r'\bday of discharge\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bprior to discharge\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bupon discharge\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bat discharge\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\b(discharge|discharged)\s+(home|to home|to rehab|to rehabilitation|to snf)\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bdischarge weight\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bdischarge creatinine\b', ' ', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'\bdischarge medications?\b', ' ', cleaned_text, flags=re.IGNORECASE)
    return cleaned_text


def run_metamap(text: str, use_context_negation: bool = False) -> str:
    text = clean_clinical_text(text)
    metamap_dir = METAMAP_BIN.parent
    command = [
        str(METAMAP_BIN),
        '--pipe',
        f'--indexdir={METAMAP_INDEX_DIR}',
    ]
    if use_context_negation:
        command.append('--usecontext')

    result = subprocess.run(
        command,
        input=text,
        text=True,
        capture_output=True,
        cwd=str(metamap_dir),
        shell=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr)
    return result.stdout


def extract_matched_text(trigger_info: str):
    if not trigger_info:
        return None
    quoted_parts = re.findall(r'"([^"]+)"', trigger_info)
    if not quoted_parts:
        return None
    return quoted_parts[-1].strip() or None


def extract_symptoms(metamap_output: str):
    symptoms = []
    for line in metamap_output.strip().split('\n'):
        if not line or '|MMI|' not in line:
            continue
        parts = line.split('|')
        if len(parts) < 5:
            continue
        try:
            trigger_info = parts[6] if len(parts) > 6 else ''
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
    symptoms.sort(key=lambda x: x['score'], reverse=True)
    return symptoms


def filter_symptom_semantic_types(symptoms, allowed_types=None):
    if allowed_types is None:
        allowed_types = ['[sosy]', '[menp]']
    filtered = []
    for symptom in symptoms:
        sem_types = symptom.get('semantic_types', '')
        if sem_types and any(sem_type in sem_types.lower() for sem_type in allowed_types):
            filtered.append(symptom)
    return filtered


def get_negation_candidates(symptom):
    candidates = []
    for key in ['matched_text', 'concept_name']:
        value = symptom.get(key)
        if value and value not in candidates:
            candidates.append(value)
    return candidates


def is_negated(text: str, concept_texts, context_window: int = 30) -> bool:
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
            start_pos = max(0, match.start() - context_window * 6)
            context_before = text[start_pos:match.start()].lower()
            local_context = clause_break_pattern.split(context_before)[-1]
            for marker in negation_markers:
                if re.search(marker, local_context):
                    return True
    return False


def load_split_discharge_notes(discharge_gz_path: Path, split_csv_path: Path, chunksize: int = 50000) -> pd.DataFrame:
    split_df = pd.read_csv(split_csv_path, usecols=['note_id'])
    target_ids = set(split_df['note_id'].astype(str))
    collected = []

    for chunk in pd.read_csv(discharge_gz_path, compression='gzip', chunksize=chunksize):
        if 'note_id' not in chunk.columns or 'text' not in chunk.columns or 'subject_id' not in chunk.columns:
            raise ValueError(f'Expected columns note_id, subject_id, text. Found: {chunk.columns.tolist()}')
        chunk['note_id'] = chunk['note_id'].astype(str)
        matched = chunk[chunk['note_id'].isin(target_ids)][['note_id', 'subject_id', 'text']].copy()
        if not matched.empty:
            collected.append(matched)

    if not collected:
        return pd.DataFrame(columns=['note_id', 'subject_id', 'text'])

    df = pd.concat(collected, ignore_index=True)
    df = df.drop_duplicates(subset=['note_id']).reset_index(drop=True)
    return df


def build_concept_pairs_for_note(row):
    pairs = []
    seen_cuis = set()
    for label, cui in zip(row['symptoms'], row['cui']):
        if not cui or cui in seen_cuis:
            continue
        seen_cuis.add(cui)
        pairs.append((cui, label))
    return pairs


def clean_note_symptoms(df):
    df = df.copy()
    df['symptoms'] = df['symptoms'].apply(parse_list_column)
    df['cui'] = df['cui'].apply(parse_list_column)
    df['concept_pairs'] = df.apply(build_concept_pairs_for_note, axis=1)
    df['concept_pairs'] = df['concept_pairs'].apply(lambda pairs: sorted(pairs, key=lambda x: x[1]))
    df['symptoms'] = df['concept_pairs'].apply(lambda pairs: [label for _, label in pairs])
    df['cui'] = df['concept_pairs'].apply(lambda pairs: [cui for cui, _ in pairs])
    df = df[df['concept_pairs'].apply(len) >= 2].copy()
    return df


def build_label_map(df):
    label_map = {}
    for pairs in df['concept_pairs']:
        for cui, label in pairs:
            label_map.setdefault(cui, label)
    return label_map


def build_node_frequency(df):
    counter = Counter()
    for cui_list in df['cui']:
        counter.update(cui_list)
    return counter


def filter_notes_by_node_frequency(df, node_frequency, min_node_frequency):
    filtered_df = df.copy()
    filtered_df['concept_pairs'] = filtered_df['concept_pairs'].apply(
        lambda pairs: [(cui, label) for cui, label in pairs if node_frequency[cui] >= min_node_frequency]
    )
    filtered_df['symptoms'] = filtered_df['concept_pairs'].apply(lambda pairs: [label for _, label in pairs])
    filtered_df['cui'] = filtered_df['concept_pairs'].apply(lambda pairs: [cui for cui, _ in pairs])
    filtered_df = filtered_df[filtered_df['concept_pairs'].apply(len) >= 2].copy()
    return filtered_df


def build_edge_counter(df):
    pair_counter = Counter()
    for cui_list in df['cui']:
        pair_counter.update(combinations(cui_list, 2))
    return pair_counter


def edge_counter_to_dataframe(pair_counter, label_map):
    edge_df = pd.DataFrame(
        [(src, tgt, wt) for (src, tgt), wt in pair_counter.items()],
        columns=['source_cui', 'target_cui', 'weight'],
    )
    if edge_df.empty:
        return edge_df
    edge_df['source_label'] = edge_df['source_cui'].map(label_map)
    edge_df['target_label'] = edge_df['target_cui'].map(label_map)
    return edge_df.sort_values('weight', ascending=False).reset_index(drop=True)


def filter_edge_dataframe(edge_df, min_edge_weight):
    if edge_df.empty or min_edge_weight <= 1:
        return edge_df
    return edge_df[edge_df['weight'] >= min_edge_weight].copy().reset_index(drop=True)


def add_edge_metrics(edge_df, node_frequency, total_notes):
    if edge_df.empty:
        return edge_df
    metric_df = edge_df.copy()
    metric_df['source_note_frequency'] = metric_df['source_cui'].map(node_frequency)
    metric_df['target_note_frequency'] = metric_df['target_cui'].map(node_frequency)
    union = metric_df['source_note_frequency'] + metric_df['target_note_frequency'] - metric_df['weight']
    metric_df['jaccard'] = metric_df['weight'] / union
    metric_df['lift'] = (metric_df['weight'] * total_notes) / (metric_df['source_note_frequency'] * metric_df['target_note_frequency'])
    return metric_df.sort_values('weight', ascending=False).reset_index(drop=True)


def build_networkx_graph(edge_df):
    graph = nx.Graph()
    for _, row in edge_df.iterrows():
        graph.add_edge(row['source_cui'], row['target_cui'], weight=row['weight'])
    return graph


def save_node_list(graph, label_map, node_frequency, output_path):
    weighted_degrees = dict(graph.degree(weight='weight'))
    node_df = pd.DataFrame([
        {
            'cui': node,
            'label': label_map.get(node, node),
            'note_frequency': node_frequency[node],
            'weighted_degree': weighted_degrees[node],
        }
        for node in graph.nodes()
    ]).sort_values(['weighted_degree', 'note_frequency'], ascending=False)
    node_df.to_csv(output_path, index=False)


def visualize_graph(graph, label_map, output_path, max_nodes=30):
    if graph.number_of_nodes() == 0:
        return
    weighted_degrees = dict(graph.degree(weight='weight'))
    top_nodes = sorted(weighted_degrees, key=weighted_degrees.get, reverse=True)[:max_nodes]
    subgraph = graph.subgraph(top_nodes).copy()
    plt.figure(figsize=(14, 10))
    pos = nx.spring_layout(subgraph, seed=42)
    edge_widths = [max(1, subgraph[u][v]['weight'] / 2) for u, v in subgraph.edges()]
    nx.draw_networkx_nodes(subgraph, pos, node_size=1800)
    nx.draw_networkx_labels(subgraph, pos, labels={node: label_map.get(node, node) for node in subgraph.nodes()}, font_size=9)
    nx.draw_networkx_edges(subgraph, pos, width=edge_widths)
    nx.draw_networkx_edge_labels(subgraph, pos, edge_labels={(u, v): subgraph[u][v]['weight'] for u, v in subgraph.edges()}, font_size=8)
    plt.title(f'Symptom Co-occurrence Graph (Top {len(top_nodes)} Nodes)')
    plt.axis('off')
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()


def load_processed_note_ids(progress_path: Path):
    if not progress_path.exists():
        return set()
    try:
        payload = json.loads(progress_path.read_text(encoding='utf-8'))
    except json.JSONDecodeError:
        return set()
    return {str(note_id) for note_id in payload.get('processed_note_ids', [])}


def save_processed_note_ids(progress_path: Path, processed_note_ids):
    payload = {
        'processed_note_ids': sorted(processed_note_ids),
        'processed_count': len(processed_note_ids),
    }
    progress_path.write_text(json.dumps(payload, indent=2), encoding='utf-8')


def process_note(record):
    cleaned_text = clean_clinical_text(record['text'])
    raw_output = run_metamap(record['text'], use_context_negation=record['use_metamap_negation'])
    symptoms = extract_symptoms(raw_output)
    symptoms = filter_symptom_semantic_types(symptoms, allowed_types=record['allowed_semantic_types'])
    symptoms = filter_extracted_symptoms(symptoms)
    if record['min_score'] is not None:
        symptoms = [symptom for symptom in symptoms if symptom['score'] >= record['min_score']]

    filtered_symptoms = []
    for symptom in symptoms:
        if not record['skip_python_negation']:
            negation_candidates = get_negation_candidates(symptom)
            if is_negated(cleaned_text, negation_candidates):
                continue
        symptom['note_id'] = record['note_id']
        symptom['subject_id'] = record['subject_id']
        filtered_symptoms.append(symptom)
    return filtered_symptoms


def build_graph_outputs(grouped_csv_path, output_dir, min_node_frequency, min_edge_weight, max_visualize_nodes, build_visualization=False):
    df = pd.read_csv(grouped_csv_path)
    df = clean_note_symptoms(df)
    label_map = build_label_map(df)
    node_frequency = build_node_frequency(df)
    total_notes = len(df)

    if min_node_frequency > 1:
        df = filter_notes_by_node_frequency(df, node_frequency, min_node_frequency)
        label_map = build_label_map(df)
        node_frequency = build_node_frequency(df)
        total_notes = len(df)

    pair_counter = build_edge_counter(df)
    edge_df = edge_counter_to_dataframe(pair_counter, label_map)
    edge_df = filter_edge_dataframe(edge_df, min_edge_weight)
    edge_df = add_edge_metrics(edge_df, node_frequency, total_notes)
    edge_csv_path = output_dir / 'symptom_edge_list.csv'
    edge_df.to_csv(edge_csv_path, index=False)

    graph = build_networkx_graph(edge_df)
    filtered_node_frequency = {node: node_frequency[node] for node in graph.nodes()}
    node_csv_path = output_dir / 'symptom_node_list.csv'
    save_node_list(graph, label_map, filtered_node_frequency, node_csv_path)

    if build_visualization:
        visualize_graph(graph, label_map, output_dir / 'symptom_graph_top_nodes.png', max_nodes=max_visualize_nodes)

    print('Graph nodes:', graph.number_of_nodes())
    print('Graph edges:', graph.number_of_edges())
    print('Saved graph outputs to:', output_dir)
"""
        ),
        code_cell(
            """
allowed_semantic_types = normalize_semantic_types(SEMANTIC_TYPES)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
GRAPH_DIR = OUTPUT_DIR / 'graph'
GRAPH_DIR.mkdir(parents=True, exist_ok=True)
GROUPED_OUTPUT = OUTPUT_DIR / 'symptoms_extract.csv'
DETAILED_OUTPUT = OUTPUT_DIR / 'symptoms_extract_detailed.csv'
PROGRESS_OUTPUT = OUTPUT_DIR / 'processed_note_ids.json'

split_note_ids = pd.read_csv(SPLIT_CSV_PATH, usecols=['note_id'])
print('Split note count:', len(split_note_ids))
print(split_note_ids.head())

notes_df = load_split_discharge_notes(RUNTIME_GZ_PATH, SPLIT_CSV_PATH)
print('Loaded matching split notes from runtime:', len(notes_df))
print(notes_df.head(2).to_string())
"""
        ),
        code_cell(
            """
existing_detailed_df = pd.DataFrame(
    columns=['subject_id', 'note_id', 'concept_name', 'cui', 'score', 'semantic_types']
)
processed_note_ids = load_processed_note_ids(PROGRESS_OUTPUT)

if DETAILED_OUTPUT.exists():
    existing_detailed_df = pd.read_csv(DETAILED_OUTPUT)
    print('Found existing detailed output rows:', len(existing_detailed_df))

if processed_note_ids:
    notes_df = notes_df[~notes_df['note_id'].astype(str).isin(processed_note_ids)].copy()
    print('Remaining notes after resume filter:', len(notes_df))

if notes_df.empty:
    print('No new notes left to process for this split.')
else:
    records = []
    for _, row in notes_df.iterrows():
        records.append({
            'note_id': row['note_id'],
            'subject_id': row['subject_id'],
            'text': row['text'],
            'min_score': MIN_SCORE,
            'allowed_semantic_types': allowed_semantic_types,
            'use_metamap_negation': USE_METAMAP_NEGATION,
            'skip_python_negation': SKIP_PYTHON_NEGATION,
        })

    print(f'Submitting {len(records)} notes to {MAX_WORKERS} workers...')
    all_symptoms = []
    completed = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_to_note = {executor.submit(process_note, record): record['note_id'] for record in records}
        for future in as_completed(future_to_note):
            note_id = future_to_note[future]
            symptoms = future.result()
            all_symptoms.extend(symptoms)
            processed_note_ids.add(str(note_id))
            completed += 1
            if completed % 25 == 0 or completed == len(records):
                print(f'Completed {completed}/{len(records)} notes')

    symptoms_df = pd.DataFrame(all_symptoms)

    if symptoms_df.empty:
        new_detailed_df = pd.DataFrame(
            columns=['subject_id', 'note_id', 'concept_name', 'cui', 'score', 'semantic_types']
        )
    else:
        new_detailed_df = symptoms_df[
            ['subject_id', 'note_id', 'concept_name', 'cui', 'score', 'semantic_types']
        ].copy()

    detailed_df = pd.concat([existing_detailed_df, new_detailed_df], ignore_index=True)

    if detailed_df.empty:
        grouped_df = pd.DataFrame(columns=['note_id', 'subject_id', 'symptoms', 'cui'])
    else:
        grouped_df = (
            detailed_df.groupby(['note_id', 'subject_id'], dropna=False)
            .agg({'concept_name': list, 'cui': list})
            .reset_index()
        )
        grouped_df.columns = ['note_id', 'subject_id', 'symptoms', 'cui']

    detailed_df.to_csv(DETAILED_OUTPUT, index=False)
    grouped_df.to_csv(GROUPED_OUTPUT, index=False)
    save_processed_note_ids(PROGRESS_OUTPUT, processed_note_ids)

    print('=' * 80)
    print('EXTRACTION SUMMARY')
    print('=' * 80)
    print('Processed notes in this split output:', grouped_df['note_id'].nunique() if not grouped_df.empty else 0)
    print('Total mention rows:', len(detailed_df))
    print('Unique symptoms:', detailed_df['concept_name'].nunique() if not detailed_df.empty else 0)
    print('Grouped CSV:', GROUPED_OUTPUT)
    print('Detailed CSV:', DETAILED_OUTPUT)
    print('Processed tracker:', PROGRESS_OUTPUT)
"""
        ),
        code_cell(
            """
if BUILD_GRAPH:
    build_graph_outputs(
        grouped_csv_path=GROUPED_OUTPUT,
        output_dir=GRAPH_DIR,
        min_node_frequency=MIN_NODE_FREQUENCY,
        min_edge_weight=MIN_EDGE_WEIGHT,
        max_visualize_nodes=MAX_VISUALIZE_NODES,
        build_visualization=False,
    )
else:
    print('BUILD_GRAPH is False, skipping graph generation.')
"""
        ),
        markdown_cell(
            """
## Team Split Files

Upload one of the generated team split CSVs to Drive and point `SPLIT_CSV_PATH` at it.

Expected split file format:
- one column named `note_id`
- 30,000 note IDs per teammate

After all five runs finish, concatenate the resulting grouped or detailed CSV outputs downstream.
"""
        ),
    ]

    return {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.11",
            },
            "colab": {
                "name": "colab_parallel_symptom_pipeline.ipynb",
                "provenance": [],
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    notebook = build_notebook()
    OUTPUT_PATH.write_text(json.dumps(notebook, indent=2), encoding="utf-8")
    print(OUTPUT_PATH)


if __name__ == "__main__":
    main()
