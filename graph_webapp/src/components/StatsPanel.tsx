import type { GraphMetadata, GraphStats } from "../types";

type StatsPanelProps = {
  metadata: GraphMetadata;
  stats: GraphStats;
};

export default function StatsPanel({ metadata, stats }: StatsPanelProps) {
  return (
    <section className="panel stats-panel">
      <div className="stat-card">
        <span className="stat-label">Run</span>
        <strong>{metadata.runName}</strong>
      </div>
      <div className="stat-card">
        <span className="stat-label">Visible nodes</span>
        <strong>{stats.visibleNodeCount}</strong>
      </div>
      <div className="stat-card">
        <span className="stat-label">Visible edges</span>
        <strong>{stats.visibleEdgeCount}</strong>
      </div>
      <div className="stat-card">
        <span className="stat-label">Raw graph size</span>
        <strong>
          {metadata.nodeCount} nodes / {metadata.edgeCount} edges
        </strong>
      </div>
    </section>
  );
}
