export type GraphNode = {
  id: string;
  label: string;
  noteFrequency: number;
  weightedDegree: number;
};

export type GraphEdge = {
  id: string;
  source: string;
  target: string;
  weight: number;
  sourceLabel: string;
  targetLabel: string;
};

export type GraphMetadata = {
  runName: string;
  nodeCount: number;
  edgeCount: number;
  sourceNodeCsv: string;
  sourceEdgeCsv: string;
};

export type GraphData = {
  metadata: GraphMetadata;
  nodes: GraphNode[];
  edges: GraphEdge[];
};

export type GraphStats = {
  visibleNodeCount: number;
  visibleEdgeCount: number;
  maxNodeFrequency: number;
  maxEdgeWeight: number;
};

export type SelectedNode = {
  kind: "node";
  node: GraphNode;
  neighbors: GraphNode[];
  incidentEdges: GraphEdge[];
};

export type SelectedEdge = {
  kind: "edge";
  edge: GraphEdge;
};

export type SelectionState = SelectedNode | SelectedEdge | null;
