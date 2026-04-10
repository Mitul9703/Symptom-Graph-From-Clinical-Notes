import ast
from pathlib import Path

import pandas as pd


# These concepts were reviewed from the current symptom vocabulary and removed
# only when they were clearly administrative artifacts, umbrella buckets, or
# diagnosis/procedure-specific pseudo-symptoms rather than reusable symptom nodes.
EXCLUDED_SYMPTOM_CUIS: dict[str, str] = {
    "C2926602": "Administrative discharge artifact rather than bodily discharge symptom.",
    "C1457887": "Umbrella bucket concept rather than a specific symptom.",
    "C0037088": "Umbrella bucket concept rather than a specific symptom.",
    "C0037090": "Umbrella bucket concept rather than a specific symptom.",
    "C0235031": "Umbrella neurologic bucket rather than a specific symptom.",
    "C0751378": "Umbrella neurologic bucket rather than a specific symptom.",
    "C0574785": "Umbrella urinary bucket rather than a specific symptom.",
    "C3494358": "Umbrella prodromal bucket rather than a specific symptom.",
    "C0525041": "Broad manifestation bucket rather than a specific symptom.",
    "C0221423": "Generic finding concept, not a specific symptom.",
    "C0577573": "Generic body-region finding, not a symptom.",
    "C2106654": "History statement rather than an active symptom.",
    "C5238761": "Disease-specific pseudo-symptom concept.",
    "C5238862": "Disease-specific pseudo-symptom concept.",
    "C3160897": "Etiology-specific diagnosis label rather than generic symptom node.",
    "C0020450": "Diagnosis label rather than reusable symptom node.",
    "C0520904": "Procedure-specific concept rather than generic symptom node.",
    "C0030201": "Procedure-specific concept rather than generic symptom node.",
    "C1619712": "Procedure-specific concept rather than generic symptom node.",
    "C5544465": "Diagnosis label rather than reusable symptom node.",
    "C0086132": "Broad affective symptom bucket rather than a specific symptom node.",
    "C0087169": "Broad withdrawal bucket rather than a specific symptom node.",
    "C5441521": "Generic complaint finding rather than a reusable symptom node.",
    "C0302539": "Broad neurologic-event wording rather than a specific symptom node.",
    "C0424790": "Observation-style concept rather than a symptom node.",
    "C0015411": "Broad manifestation bucket rather than a specific symptom node.",
    "C0750731": "Generic physical-appearance concept rather than a symptom node.",
    "C0234375": "Overly specific low-signal tremor variant not useful for the shared graph.",
    "C0520909": "Procedure-specific postoperative concept rather than generic symptom node.",
    "C2215257": "Procedure-specific postoperative concept rather than generic symptom node.",
}


def parse_list_column(value):
    if pd.isna(value):
        return []
    if isinstance(value, list):
        return value
    return ast.literal_eval(value)


def is_curated_symptom_allowed(cui: str | None) -> bool:
    return bool(cui) and cui not in EXCLUDED_SYMPTOM_CUIS


def filter_extracted_symptoms(symptoms: list[dict]) -> list[dict]:
    return [symptom for symptom in symptoms if is_curated_symptom_allowed(symptom.get("cui"))]


def filter_detailed_symptom_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "cui" not in df.columns:
        return df.copy()
    filtered_df = df[df["cui"].astype(str).map(is_curated_symptom_allowed)].copy()
    return filtered_df.reset_index(drop=True)


def filter_grouped_symptom_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()

    filtered_df = df.copy()
    filtered_df["symptoms"] = filtered_df["symptoms"].apply(parse_list_column)
    filtered_df["cui"] = filtered_df["cui"].apply(parse_list_column)

    filtered_pairs = filtered_df.apply(
        lambda row: [
            (label, cui)
            for label, cui in zip(row["symptoms"], row["cui"])
            if is_curated_symptom_allowed(cui)
        ],
        axis=1,
    )

    filtered_df["symptoms"] = filtered_pairs.apply(lambda pairs: [label for label, _ in pairs])
    filtered_df["cui"] = filtered_pairs.apply(lambda pairs: [cui for _, cui in pairs])
    filtered_df = filtered_df[filtered_df["cui"].apply(len) > 0].copy()

    return filtered_df.reset_index(drop=True)


def write_exclusion_report(output_path: Path) -> None:
    report_df = pd.DataFrame(
        [
            {"cui": cui, "reason": reason}
            for cui, reason in EXCLUDED_SYMPTOM_CUIS.items()
        ]
    ).sort_values("cui")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_df.to_csv(output_path, index=False)
