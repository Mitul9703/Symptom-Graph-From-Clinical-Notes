import CytoscapeComponent from "react-cytoscapejs";
import cytoscape from "cytoscape";
import coseBilkent from "cytoscape-cose-bilkent";
import { useEffect, useMemo, useRef } from "react";
import type {
  Core,
  ElementDefinition,
  EventObjectEdge,
  EventObjectNode,
  LayoutOptions,
} from "cytoscape";
import type { GraphEdge, GraphNode } from "../types";

cytoscape.use(coseBilkent);

type GraphCanvasProps = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  onNodeSelect: (nodeId: string) => void;
  onEdgeSelect: (edgeId: string) => void;
  onBackgroundSelect: () => void;
};

function nodeSize(noteFrequency: number, maxNodeFrequency: number): number {
  if (maxNodeFrequency <= 0) {
    return 20;
  }
  const normalized = noteFrequency / maxNodeFrequency;
  return 16 + normalized * 34;
}

function edgeWidth(weight: number, maxEdgeWeight: number): number {
  if (maxEdgeWeight <= 0) {
    return 1.6;
  }
  const normalized = weight / maxEdgeWeight;
  return 1.4 + normalized * 7;
}

export default function GraphCanvas({
  nodes,
  edges,
  selectedNodeId,
  selectedEdgeId,
  onNodeSelect,
  onEdgeSelect,
  onBackgroundSelect,
}: GraphCanvasProps) {
  const cyRef = useRef<Core | null>(null);
  const lastFocusedNodeRef = useRef<string | null>(null);

  const maxNodeFrequency = useMemo(
    () => nodes.reduce((max, node) => Math.max(max, node.noteFrequency), 0),
    [nodes],
  );
  const maxEdgeWeight = useMemo(
    () => edges.reduce((max, edge) => Math.max(max, edge.weight), 0),
    [edges],
  );

  const elements = useMemo<ElementDefinition[]>(() => {
    const nodeElements: ElementDefinition[] = nodes.map((node) => ({
      data: {
        id: node.id,
        label: node.label,
        noteFrequency: node.noteFrequency,
        weightedDegree: node.weightedDegree,
        size: nodeSize(node.noteFrequency, maxNodeFrequency),
        featured: node.weightedDegree > maxNodeFrequency * 3 ? "true" : "false",
      },
    }));

    const edgeElements: ElementDefinition[] = edges.map((edge) => ({
      data: {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        weight: edge.weight,
        sourceLabel: edge.sourceLabel,
        targetLabel: edge.targetLabel,
        width: edgeWidth(edge.weight, maxEdgeWeight),
      },
    }));

    return [...nodeElements, ...edgeElements];
  }, [nodes, edges, maxNodeFrequency, maxEdgeWeight]);

  const layout = useMemo<LayoutOptions>(
    () => ({
      name: "cose-bilkent",
      animate: true,
      animationDuration: 1500,
      fit: true,
      padding: 110,
      randomize: true,
      nodeRepulsion: 180000,
      idealEdgeLength: 220,
      edgeElasticity: 0.08,
      gravity: 0.03,
      nestingFactor: 0.9,
      numIter: 5000,
      tile: true,
      nodeDimensionsIncludeLabels: true,
    }),
    [],
  );

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) {
      return;
    }

    cy.elements().removeClass("is-selected is-faded is-neighbor");

    if (selectedEdgeId) {
      const selectedEdge = cy.getElementById(selectedEdgeId);
      if (selectedEdge.nonempty()) {
        selectedEdge.addClass("is-selected");
        const connectedNodes = selectedEdge.connectedNodes();
        connectedNodes.addClass("is-neighbor");
        connectedNodes.connectedEdges().addClass("is-neighbor");
        cy.elements().difference(selectedEdge.union(connectedNodes)).addClass("is-faded");
        cy.animate({
          fit: {
            eles: selectedEdge.union(connectedNodes),
            padding: 120,
          },
          duration: 450,
        });
      }
      return;
    }

    if (selectedNodeId) {
      const selectedNode = cy.getElementById(selectedNodeId);
      if (selectedNode.nonempty()) {
        const neighborhood = selectedNode.closedNeighborhood();
        selectedNode.addClass("is-selected");
        selectedNode.neighborhood("node").addClass("is-neighbor");
        selectedNode.connectedEdges().addClass("is-neighbor");
        cy.elements().difference(neighborhood).addClass("is-faded");

        if (lastFocusedNodeRef.current !== selectedNodeId) {
          neighborhood.layout({
            name: "cose-bilkent",
            animate: true,
            animationDuration: 1200,
            fit: false,
            padding: 220,
            randomize: false,
            nodeRepulsion: 380000,
            idealEdgeLength: 320,
            edgeElasticity: 0.04,
            gravity: 0.01,
            nestingFactor: 0.7,
            numIter: 3000,
            tile: false,
            nodeDimensionsIncludeLabels: true,
          }).run();

          cy.animate({
            fit: {
              eles: neighborhood,
              padding: 240,
            },
            duration: 900,
          });

          lastFocusedNodeRef.current = selectedNodeId;
        }
      }
      return;
    }

    if (lastFocusedNodeRef.current) {
      cy.layout({
        name: "cose-bilkent",
        animate: true,
        animationDuration: 1300,
        fit: true,
        padding: 110,
        randomize: false,
        nodeRepulsion: 180000,
        idealEdgeLength: 220,
        edgeElasticity: 0.08,
        gravity: 0.03,
        nestingFactor: 0.9,
        numIter: 4500,
        tile: true,
        nodeDimensionsIncludeLabels: true,
      }).run();
      lastFocusedNodeRef.current = null;
    } else {
      cy.fit(undefined, 110);
    }
  }, [selectedNodeId, selectedEdgeId, elements]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) {
      return;
    }

    if (!selectedNodeId && !selectedEdgeId) {
      cy.elements().removeClass("has-label");
      cy.nodes('[featured = "true"]').addClass("has-label");
      return;
    }

    if (selectedNodeId) {
      const selectedNode = cy.getElementById(selectedNodeId);
      if (selectedNode.nonempty()) {
        cy.elements().removeClass("has-label");
        selectedNode.closedNeighborhood().addClass("has-label");
      }
      return;
    }

    if (selectedEdgeId) {
      const selectedEdge = cy.getElementById(selectedEdgeId);
      if (selectedEdge.nonempty()) {
        cy.elements().removeClass("has-label");
        selectedEdge.connectedNodes().addClass("has-label");
      }
    }
  }, [selectedNodeId, selectedEdgeId, elements]);

  const stylesheet = useMemo(
    () => [
      {
        selector: "node",
        style: {
          "background-color": "#0f766e",
          label: "",
          color: "#f8fafc",
          "font-size": 10,
          "font-family": "Avenir Next, Segoe UI, sans-serif",
          "text-wrap": "wrap",
          "text-max-width": 120,
          "text-valign": "center",
          "text-halign": "right",
          "text-margin-x": 18,
          "border-width": 2,
          "border-color": "#164e63",
          width: "data(size)",
          height: "data(size)",
          "transition-property":
            "background-color, border-color, opacity, width, height, color",
          "transition-duration": "250ms",
        },
      },
      {
        selector: "node.has-label",
        style: {
          label: "data(label)",
        },
      },
      {
        selector: "edge",
        style: {
          width: "data(width)",
          "line-color": "#475569",
          "curve-style": "bezier",
          opacity: 0.05,
          label: "",
          color: "#cbd5e1",
          "font-size": 10,
          "text-background-color": "#0f172a",
          "text-background-opacity": 0.85,
          "text-background-padding": 2,
          "text-rotation": "autorotate",
        },
      },
      {
        selector: "node.is-selected",
        style: {
          "background-color": "#f97316",
          "border-color": "#ffedd5",
          label: "data(label)",
          opacity: 1,
          "z-index": 999,
        },
      },
      {
        selector: "edge.is-selected",
        style: {
          "line-color": "#f97316",
          label: "data(weight)",
          opacity: 1,
          "z-index": 999,
        },
      },
      {
        selector: "node.is-neighbor",
        style: {
          "background-color": "#2563eb",
          "border-color": "#bfdbfe",
          label: "data(label)",
          opacity: 1,
        },
      },
      {
        selector: "edge.is-neighbor",
        style: {
          opacity: 0.2,
          "line-color": "#64748b",
        },
      },
      {
        selector: ".is-faded",
        style: {
          opacity: 0.04,
        },
      },
    ],
    [],
  );

  return (
    <CytoscapeComponent
      elements={elements}
      layout={layout}
      stylesheet={stylesheet}
      style={{ width: "100%", height: "100%" }}
      cy={(cy) => {
        cyRef.current = cy;

        cy.off("tap");
        cy.on("tap", "node", (event: EventObjectNode) => {
          onNodeSelect(event.target.id());
        });
        cy.on("tap", "edge", (event: EventObjectEdge) => {
          onEdgeSelect(event.target.id());
        });
        cy.on("tap", (event) => {
          if (event.target === cy) {
            onBackgroundSelect();
          }
        });

        cy.nodes('[featured = "true"]').addClass("has-label");
      }}
    />
  );
}
