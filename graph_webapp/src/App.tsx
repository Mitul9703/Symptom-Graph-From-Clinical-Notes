import { useEffect, useMemo, useState } from "react";
import GraphCanvas from "./components/GraphCanvas";
import DetailsPanel from "./components/DetailsPanel";
import { loadGraphData } from "./lib/loadGraphData";
import type {
  GraphData,
  GraphEdge,
  GraphNode,
  NeighborSummary,
  SelectionState,
} from "./types";

function buildEdgeId(edge: GraphEdge): string {
  return edge.id;
}

export default function App() {
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [minNodeFrequency, setMinNodeFrequency] = useState(1);
  const [minEdgeWeight, setMinEdgeWeight] = useState(1);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);

  useEffect(() => {
    loadGraphData()
      .then((data) => {
        setGraphData(data);
      })
      .catch((loadError) => {
        const message = loadError instanceof Error ? loadError.message : String(loadError);
        setError(message);
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  const maxNodeFrequency = useMemo(
    () => graphData?.nodes.reduce((max, node) => Math.max(max, node.noteFrequency), 1) ?? 1,
    [graphData],
  );
  const maxEdgeWeight = useMemo(
    () => graphData?.edges.reduce((max, edge) => Math.max(max, edge.weight), 1) ?? 1,
    [graphData],
  );

  const filteredNodes = useMemo(() => {
    if (!graphData) {
      return [];
    }

    const normalizedQuery = searchQuery.trim().toLowerCase();

    return graphData.nodes.filter((node) => {
      if (node.noteFrequency < minNodeFrequency) {
        return false;
      }

      if (!normalizedQuery) {
        return true;
      }

      return (
        node.label.toLowerCase().includes(normalizedQuery) ||
        node.id.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [graphData, minNodeFrequency, searchQuery]);

  const visibleNodeIds = useMemo(
    () => new Set(filteredNodes.map((node) => node.id)),
    [filteredNodes],
  );

  const filteredEdges = useMemo(() => {
    if (!graphData) {
      return [];
    }

    return graphData.edges.filter((edge) => {
      if (edge.weight < minEdgeWeight) {
        return false;
      }
      return visibleNodeIds.has(edge.source) && visibleNodeIds.has(edge.target);
    });
  }, [graphData, minEdgeWeight, visibleNodeIds]);

  const connectedNodeIds = useMemo(() => {
    const ids = new Set<string>();
    filteredEdges.forEach((edge) => {
      ids.add(edge.source);
      ids.add(edge.target);
    });
    return ids;
  }, [filteredEdges]);

  const displayNodes = useMemo(() => {
    return filteredNodes.filter((node) => connectedNodeIds.has(node.id));
  }, [filteredNodes, connectedNodeIds]);

  const displayNodeMap = useMemo(
    () => new Map(displayNodes.map((node) => [node.id, node])),
    [displayNodes],
  );

  useEffect(() => {
    if (selectedNodeId && !displayNodeMap.has(selectedNodeId)) {
      setSelectedNodeId(null);
    }

    if (selectedEdgeId && !filteredEdges.some((edge) => buildEdgeId(edge) === selectedEdgeId)) {
      setSelectedEdgeId(null);
    }
  }, [selectedNodeId, selectedEdgeId, displayNodeMap, filteredEdges]);

  const selection = useMemo<SelectionState>(() => {
    if (selectedNodeId) {
      const node = displayNodeMap.get(selectedNodeId);
      if (!node) {
        return null;
      }

      const incidentEdges = filteredEdges
        .filter((edge) => edge.source === node.id || edge.target === node.id)
        .sort((left, right) => right.jaccard - left.jaccard);

      const neighborSummaries = incidentEdges
        .map((edge): NeighborSummary | null => {
          const neighborId = edge.source === node.id ? edge.target : edge.source;
          const neighbor = displayNodeMap.get(neighborId);
          if (!neighbor) {
            return null;
          }
          return { node: neighbor, edge };
        })
        .filter((item): item is NeighborSummary => Boolean(item));

      return {
        kind: "node",
        node,
        neighborsByJaccard: [...neighborSummaries].sort(
          (left, right) => right.edge.jaccard - left.edge.jaccard,
        ),
        neighborsByWeight: [...neighborSummaries].sort(
          (left, right) => right.edge.weight - left.edge.weight,
        ),
        neighborsByLift: [...neighborSummaries].sort(
          (left, right) => right.edge.lift - left.edge.lift,
        ),
        incidentEdges,
      };
    }

    if (selectedEdgeId) {
      const edge = filteredEdges.find((item) => buildEdgeId(item) === selectedEdgeId);
      if (!edge) {
        return null;
      }

      return {
        kind: "edge",
        edge,
      };
    }

    return null;
  }, [selectedNodeId, selectedEdgeId, displayNodeMap, filteredEdges]);

  const handleResetFilters = () => {
    setSearchQuery("");
    setMinNodeFrequency(1);
    setMinEdgeWeight(1);
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
  };

  if (loading) {
    return (
      <main className="app-shell loading-state">
        <div className="loading-card">Loading graph explorer...</div>
      </main>
    );
  }

  if (error || !graphData) {
    return (
      <main className="app-shell loading-state">
        <div className="loading-card error-card">
          Failed to load graph data.
          <br />
          {error}
        </div>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <section className="workspace">
        <DetailsPanel
          searchQuery={searchQuery}
          onSearchQueryChange={setSearchQuery}
          minNodeFrequency={minNodeFrequency}
          maxNodeFrequency={Math.max(1, maxNodeFrequency)}
          onMinNodeFrequencyChange={setMinNodeFrequency}
          minEdgeWeight={minEdgeWeight}
          maxEdgeWeight={Math.max(1, maxEdgeWeight)}
          onMinEdgeWeightChange={setMinEdgeWeight}
          visibleNodeCount={displayNodes.length}
          visibleEdgeCount={filteredEdges.length}
          totalNodeCount={graphData.metadata.nodeCount}
          totalEdgeCount={graphData.metadata.edgeCount}
          onResetView={handleResetFilters}
          selection={selection}
        />

        <section className="graph-stage">
          <div className="graph-titlebar">
            <div>
              <p className="graph-kicker">Symptom Graph Explorer</p>
              <h1>{graphData.metadata.runName}</h1>
            </div>
            <div className="graph-toolbar">
              <button className="ghost-button" onClick={handleResetFilters}>
                Clear selection
              </button>
            </div>
          </div>

          <GraphCanvas
            nodes={displayNodes}
            edges={filteredEdges}
            selectedNodeId={selectedNodeId}
            selectedEdgeId={selectedEdgeId}
            onNodeSelect={(nodeId) => {
              setSelectedNodeId(nodeId);
              setSelectedEdgeId(null);
            }}
            onEdgeSelect={(edgeId) => {
              setSelectedEdgeId(edgeId);
              setSelectedNodeId(null);
            }}
            onBackgroundSelect={() => {
              setSelectedNodeId(null);
              setSelectedEdgeId(null);
            }}
          />
        </section>
      </section>
    </main>
  );
}
