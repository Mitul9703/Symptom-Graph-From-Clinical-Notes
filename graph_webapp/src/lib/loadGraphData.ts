import type { GraphData } from "../types";

const GRAPH_DATA_URL = "/data/symptom-graph.json";

export async function loadGraphData(): Promise<GraphData> {
  const response = await fetch(GRAPH_DATA_URL);

  if (!response.ok) {
    throw new Error(`Failed to load graph data from ${GRAPH_DATA_URL}`);
  }

  return (await response.json()) as GraphData;
}
