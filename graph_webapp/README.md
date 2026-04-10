# Graph Web App

This app provides an interactive browser interface for the Python-built symptom graph.

It does not recompute co-occurrences in JavaScript. Instead:
- Python builds the graph
- `scripts/export_graph_webapp_data.py` converts the graph CSVs to JSON
- the React app loads that JSON and focuses on visualization and interaction

## Features

- force-directed graph layout with Cytoscape `fcose`
- draggable nodes
- pan and zoom
- click-to-inspect node and edge metadata
- search by symptom label or CUI
- filters for minimum node frequency and minimum edge weight
- neighborhood highlighting for selected nodes
- edge highlighting for selected edges

## Data Source

By default, the app loads:

- [`graph_webapp/public/data/symptom-graph.json`](/Users/mitulkrishna/Documents/SMLProject/SML_implementation/graph_webapp/public/data/symptom-graph.json)

That JSON should be regenerated from the latest Python outputs with:

```bash
python3 scripts/export_graph_webapp_data.py
```

## Run Locally

From the project root:

```bash
cd graph_webapp
npm install
npm run refresh-data
npm run dev
```

Then open the local Vite URL, usually:

```text
http://localhost:4173
```

## Future RWR Support

This app is designed to support future graph algorithms like Random Walk with Restart.

The intended model is:
- Python computes RWR scores or subgraphs
- the web app loads that enriched graph data
- the UI highlights seeds, ranking scores, or recommended neighbors
