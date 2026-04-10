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
  jaccard: number;
  lift: number;
  sourceLabel: string;
  targetLabel: string;
  sourceNoteFrequency: number;
  targetNoteFrequency: number;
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

export type NeighborSummary = {
  node: GraphNode;
  edge: GraphEdge;
};

export type SelectedNode = {
  kind: "node";
  node: GraphNode;
  neighborsByJaccard: NeighborSummary[];
  neighborsByWeight: NeighborSummary[];
  neighborsByLift: NeighborSummary[];
  incidentEdges: GraphEdge[];
};

export type SelectedEdge = {
  kind: "edge";
  edge: GraphEdge;
};

export type SelectionState = SelectedNode | SelectedEdge | null;
