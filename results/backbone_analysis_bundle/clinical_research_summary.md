# Clinical Interpretation of the 44k Symptom Graph

## Scope

This summary interprets the current cleaned symptom co-occurrence graph built from:

- `42,854` note-level grouped symptom records
- `303` symptom nodes
- `7,959` weighted edges in the full cleaned graph
- a backbone-pruned algorithmic graph (`alpha = 0.2`) used for community and bridge analysis

The goal is not diagnosis prediction. The graph should be read as a map of symptom neighborhoods, mixed acute presentations, and cross-system bridge symptoms in inpatient discharge documentation.

## Main clinical result

The graph does **not** resolve into a clean organ-system taxonomy. Instead, it shows two simultaneous structures:

1. A **dense acute general-symptom core** dominated by high-prevalence symptoms.
2. Several **more specific peripheral communities** corresponding to neurologic-motor, vestibular/syncope, and musculoskeletal/radiating-pain symptom groupings.

This is clinically plausible. Discharge summaries often compress multiple symptom systems into one admission narrative, so a strongly overlapping central core is expected.

## Core finding: a broad acute symptom hub exists and is probably real

Backbone cluster `0` contains the most prevalent and globally connected symptoms:

- `Dyspnea` (`21,209` notes; `49.5%` of grouped notes)
- `Pain` (`17,683`; `41.3%`)
- `Chest Pain` (`15,321`; `35.8%`)
- `Abdominal Pain` (`15,038`; `35.1%`)
- `Constipation` (`9,850`; `23.0%`)
- `Fever` (`7,737`; `18.1%`)
- `Headache` (`7,053`; `16.5%`)
- `Nausea` (`6,521`; `15.2%`)
- `Dysuria` (`6,437`; `15.0%`)
- `Wheezing` (`6,360`; `14.8%`)

The strongest internal edges in this cluster are:

- `Chest Pain` - `Dyspnea`: `weight=12108`, `jaccard=0.496`
- `Chest Pain` - `Pain`: `8002`, `0.320`
- `Abdominal Pain` - `Dyspnea`: `8755`, `0.318`
- `Dyspnea` - `Pain`: `9032`, `0.302`
- `Abdominal Pain` - `Chest Pain`: `6460`, `0.270`

Interpretation:

- This cluster behaves like a **general acute presentation core**, not a single syndrome family.
- It captures the reality that chest, abdominal, respiratory, constitutional, and nonspecific pain symptoms frequently co-occur in inpatient notes.
- The failure of recursive clustering to split this core cleanly suggests that the overlap is intrinsic to the corpus rather than only an algorithm artifact.

## Community 1: vestibular / presyncopal / systemic inflammatory overlap

Backbone cluster `1` is anchored by:

- `Dizziness`
- `Vertigo`
- `Lightheadedness`
- `Arthralgia`
- `Myalgia`
- `Hemoptysis`
- `Hematemesis`
- `Photophobia`
- `Fatigue`
- `Pruritus`

The strongest internal edges are:

- `Dizziness` - `Vertigo`: `weight=5930`, `jaccard=0.652`, `lift=4.221`
- `Dizziness` - `Lightheadedness`: `4548`, `0.501`, `4.106`
- `Arthralgia` - `Myalgia`: `2555`, `0.545`, `7.745`

Interpretation:

- One sub-axis is clearly **vestibular/presyncopal**.
- A second sub-axis is **myalgia/arthralgia/inflammatory constitutional**.
- These are linked in discharge text because nonspecific dizziness, presyncope, diffuse pain, and inflammatory constitutional symptoms commonly coexist in systemic or undifferentiated presentations.
- This cluster is clinically interpretable, but it is broader than a single organ system.

## Community 2: neurologic-motor / seizure / altered-state neighborhood

Backbone cluster `2` is centered on:

- `Numbness`
- `Seizures`
- `Asthenia`
- `Tremor`
- `Lethargy`
- `Asterixis`
- `Weakness`
- `Restlessness`
- `Muscle Rigidity`
- `Hemiparesis`

The strongest internal edges are:

- `Action Tremor` - `Intention tremor`: `weight=360`, `jaccard=0.970`
- `Asthenia` - `Weakness`: `730`, `0.253`, `13.621`
- `Seizures` - `Tremor`: `792`, `0.152`, `3.630`
- `Numbness` - `Seizures`: `877`, `0.126`, `2.280`

Interpretation:

- This is the cleanest major neurologic community in the graph.
- It combines focal neurologic deficit symptoms (`Numbness`, `Hemiparesis`), seizure-related content, movement abnormalities, and altered-energy/mental-state symptoms.
- Clinically, this looks like a **neuro-motor / neuro-excitability / altered-state axis** rather than a pure seizure cluster.

## Community 3: musculoskeletal / axial pain / radiating pain neighborhood

Backbone cluster `3` is dominated by:

- `Back Pain`
- `Chronic pain`
- `Spasm`
- `Low Back Pain`
- `Muscle Cramp`
- `Neck Pain`
- `Breakthrough Pain`
- `Flank Pain`
- `Shoulder Pain`
- `Sciatica`

The strongest internal edges are:

- `Muscle Cramp` - `Spasm`: `weight=886`, `jaccard=0.373`, `lift=13.583`
- `Back Pain` - `Low Back Pain`: `727`, `0.141`, `3.890`
- `Flank Pain` - `Right Flank Pain`: `88`, `0.095`, `20.804`
- `Flank Pain` - `Left Flank Pain`: `77`, `0.090`, `30.783`
- `Back Pain` - `Chronic pain`: `387`, `0.068`, `1.889`

Interpretation:

- This is a strong **musculoskeletal/axial/radicular pain** community.
- The internal edges are clinically coherent and show the graph is able to recover subtype structure when the symptom family is relatively specific.
- This cluster is one of the best examples of true clinical modularity in the dataset.

## Small but high-specificity modules

Several very small communities are highly specific and internally convincing:

- `Polyuria` - `Polydipsia`
- `Anal pain` - `Rectal pain`
- `Hip joint pain` - `Hip pain`
- `Chest wall pain` - `Musculoskeletal chest pain`

Interpretation:

- These pairs show that the graph can detect highly specific local relationships.
- They are useful for validating concept quality, but they are too small to dominate the global graph structure.

## Bridge symptoms: the most clinically important layer after communities

Bridge symptoms connect otherwise different communities. They are especially important in mixed inpatient presentations.

Top bridge symptoms in the backbone graph include:

- `Dizziness`
- `Vertigo`
- `Back Pain`
- `Headache`
- `Lightheadedness`
- `Numbness`
- `Dysuria`
- `Dyspnea`
- `Myalgia`
- `Abdominal Pain`
- `Arthralgia`
- `Asthenia`
- `Chest Pain`
- `Seizures`

Clinically meaningful examples:

- `Back Pain` has a bridge ratio of `0.788`, meaning much of its connectivity crosses community boundaries rather than staying purely inside the pain cluster.
- `Dizziness` (`0.590`) and `Vertigo` (`0.603`) bridge the acute core, neurologic-motor cluster, and pain/systemic cluster.
- `Headache` (`0.553`) behaves less like a purely local symptom and more like a cross-system presentation marker.
- `Dysuria` (`0.484`) sits inside the acute core but meaningfully connects that core to other communities.

Interpretation:

- The graph is not centered on a single respiratory hub.
- Instead, it is organized around a set of **bridge symptoms that mediate overlap between general acute, vestibular, neurologic, and pain presentations**.

## Why the graph remains mixed

The strongest between-community links explain why hard clustering and RWR both run into overlap:

- Cluster `0` <-> `1`
  - `Dizziness` - `Dyspnea`: `weight=5001`, `jaccard=0.204`
  - `Dizziness` - `Headache`: `2476`, `0.191`
  - `Headache` - `Vertigo`: `2174`, `0.188`

- Cluster `0` <-> `2`
  - `Headache` - `Numbness`: `1486`, `0.151`
  - `Headache` - `Seizures`: `1298`, `0.139`

- Cluster `0` <-> `3`
  - `Back Pain` - `Dysuria`: `1001`, `0.106`
  - `Abdominal Pain` - `Back Pain`: `1728`, `0.100`
  - `Back Pain` - `Constipation`: `1239`, `0.098`

Interpretation:

- These are not random edges.
- They reflect real clinical overlap across respiratory, vestibular, neurologic, urinary, abdominal, and musculoskeletal presentations.
- This is why plain RWR collapses toward broad hubs: diffusion naturally follows these real cross-system bridges.

## Medical interpretation of the whole graph

The graph supports the following disease-agnostic symptom architecture:

1. **General acute presentation core**
   - respiratory distress, chest/abdominal pain, constitutional and GI symptoms, dysuria

2. **Vestibular-presyncopal-inflammatory axis**
   - dizziness, vertigo, lightheadedness, diffuse pain/inflammatory symptoms

3. **Neurologic-motor / seizure axis**
   - tremor, seizures, numbness, weakness, lethargy, asterixis, focal neurologic deficits

4. **Musculoskeletal / axial pain axis**
   - back, neck, flank, radicular, cramping, chronic pain

This is clinically more credible than a clean body-system taxonomy. In real inpatient notes, symptoms are documented as mixed syndromic constellations rather than isolated organ-system lists.

## What is most publishable or reportable from this graph

The strongest scientifically defensible results are:

- the existence of a **large mixed acute symptom core**
- the identification of **specific peripheral communities**
- the identification of **bridge symptoms** that connect those communities
- the observation that **backbone extraction improves community structure substantially** while preserving the mixed central core

These findings are stronger than claiming a final symptom ontology or a diagnostic classifier.

## Recommended interpretation for downstream work

- Use the **full cleaned graph** as the descriptive symptom network.
- Use the **backbone graph** for algorithmic community analysis.
- Use **community assignments plus bridge metrics** as the main scientific output.
- Treat **plain RWR results cautiously**, because the graph’s true cross-system overlap naturally pulls diffusion toward the acute core.

## Caveats

- This is a symptom co-documentation graph from discharge summaries, not a causal physiology graph.
- Edges reflect shared appearance in notes, which may encode comorbidity, documentation style, workup context, or diagnostic uncertainty.
- Some low-support tail concepts remain and should be interpreted cautiously.
- The analysis is hypothesis-generating and should not be used for patient-level decision-making.
