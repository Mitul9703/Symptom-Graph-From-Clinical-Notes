import type { SelectionState } from "../types";

type DetailsPanelProps = {
  searchQuery: string;
  onSearchQueryChange: (value: string) => void;
  minNodeFrequency: number;
  maxNodeFrequency: number;
  onMinNodeFrequencyChange: (value: number) => void;
  minEdgeWeight: number;
  maxEdgeWeight: number;
  onMinEdgeWeightChange: (value: number) => void;
  visibleNodeCount: number;
  visibleEdgeCount: number;
  totalNodeCount: number;
  totalEdgeCount: number;
  onResetView: () => void;
  selection: SelectionState;
};

export default function DetailsPanel({
  searchQuery,
  onSearchQueryChange,
  minNodeFrequency,
  maxNodeFrequency,
  onMinNodeFrequencyChange,
  minEdgeWeight,
  maxEdgeWeight,
  onMinEdgeWeightChange,
  visibleNodeCount,
  visibleEdgeCount,
  totalNodeCount,
  totalEdgeCount,
  onResetView,
  selection,
}: DetailsPanelProps) {
  const infoContent = (() => {
    if (!selection) {
      return (
        <>
          <div className="info-empty-title">Nothing selected</div>
          <p className="muted">
            Click a node or edge to inspect it. Selecting a node will open space around
            its neighborhood and fade the rest of the graph.
          </p>
        </>
      );
    }

    if (selection.kind === "edge") {
      const { edge } = selection;
      return (
        <>
          <div className="info-empty-title">Edge</div>
          <dl className="details-grid">
            <div>
              <dt>Source</dt>
              <dd>{edge.sourceLabel}</dd>
            </div>
            <div>
              <dt>Target</dt>
              <dd>{edge.targetLabel}</dd>
            </div>
            <div>
              <dt>Weight</dt>
              <dd>{edge.weight}</dd>
            </div>
            <div>
              <dt>ID</dt>
              <dd>{edge.id}</dd>
            </div>
          </dl>
        </>
      );
    }

    const { node, neighbors, incidentEdges } = selection;
    return (
      <>
        <div className="info-empty-title">{node.label}</div>
        <dl className="details-grid">
          <div>
            <dt>CUI</dt>
            <dd>{node.id}</dd>
          </div>
          <div>
            <dt>Note frequency</dt>
            <dd>{node.noteFrequency}</dd>
          </div>
          <div>
            <dt>Weighted degree</dt>
            <dd>{node.weightedDegree}</dd>
          </div>
          <div>
            <dt>Visible neighbors</dt>
            <dd>{neighbors.length}</dd>
          </div>
        </dl>

        <div className="details-section">
          <h3>Top neighbors</h3>
          {neighbors.length === 0 ? (
            <p className="muted">No visible neighbors under the current filters.</p>
          ) : (
            <ul className="plain-list">
              {neighbors.slice(0, 12).map((neighbor) => (
                <li key={neighbor.id}>
                  <span>{neighbor.label}</span>
                  <span className="list-meta">{neighbor.noteFrequency}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="details-section">
          <h3>Strongest edges</h3>
          {incidentEdges.length === 0 ? (
            <p className="muted">No visible incident edges.</p>
          ) : (
            <ul className="plain-list">
              {incidentEdges.slice(0, 12).map((edge) => (
                <li key={edge.id}>
                  <span>
                    {edge.source === node.id ? edge.targetLabel : edge.sourceLabel}
                  </span>
                  <span className="list-meta">w={edge.weight}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </>
    );
  })();

  if (!selection) {
    return (
      <aside className="sidebar-shell">
        <div className="sidebar-top">
          <div>
            <p className="sidebar-eyebrow">Info</p>
            <h2 className="sidebar-title">Symptom Graph</h2>
          </div>
          <button className="ghost-button" onClick={onResetView}>
            Reset
          </button>
        </div>

        <label className="sidebar-search">
          <input
            type="text"
            value={searchQuery}
            onChange={(event) => onSearchQueryChange(event.target.value)}
            placeholder="Search symptom or CUI"
          />
        </label>

        <div className="sidebar-metric-row">
          <div>
            <span>Visible</span>
            <strong>
              {visibleNodeCount} nodes / {visibleEdgeCount} edges
            </strong>
          </div>
          <div>
            <span>Total</span>
            <strong>
              {totalNodeCount} nodes / {totalEdgeCount} edges
            </strong>
          </div>
        </div>

        <div className="sidebar-slider">
          <span>Minimum node frequency: {minNodeFrequency}</span>
          <input
            type="range"
            min={1}
            max={Math.max(1, maxNodeFrequency)}
            value={minNodeFrequency}
            onChange={(event) => onMinNodeFrequencyChange(Number(event.target.value))}
          />
        </div>

        <div className="sidebar-slider">
          <span>Minimum edge weight: {minEdgeWeight}</span>
          <input
            type="range"
            min={1}
            max={Math.max(1, maxEdgeWeight)}
            value={minEdgeWeight}
            onChange={(event) => onMinEdgeWeightChange(Number(event.target.value))}
          />
        </div>

        <div className="sidebar-info">{infoContent}</div>
      </aside>
    );
  }

  return (
    <aside className="sidebar-shell">
      <div className="sidebar-top">
        <div>
          <p className="sidebar-eyebrow">Info</p>
          <h2 className="sidebar-title">Symptom Graph</h2>
        </div>
        <button className="ghost-button" onClick={onResetView}>
          Reset
        </button>
      </div>

      <label className="sidebar-search">
        <input
          type="text"
          value={searchQuery}
          onChange={(event) => onSearchQueryChange(event.target.value)}
          placeholder="Search symptom or CUI"
        />
      </label>

      <div className="sidebar-metric-row">
        <div>
          <span>Visible</span>
          <strong>
            {visibleNodeCount} nodes / {visibleEdgeCount} edges
          </strong>
        </div>
        <div>
          <span>Total</span>
          <strong>
            {totalNodeCount} nodes / {totalEdgeCount} edges
          </strong>
        </div>
      </div>

      <div className="sidebar-slider">
        <span>Minimum node frequency: {minNodeFrequency}</span>
        <input
          type="range"
          min={1}
          max={Math.max(1, maxNodeFrequency)}
          value={minNodeFrequency}
          onChange={(event) => onMinNodeFrequencyChange(Number(event.target.value))}
        />
      </div>

      <div className="sidebar-slider">
        <span>Minimum edge weight: {minEdgeWeight}</span>
        <input
          type="range"
          min={1}
          max={Math.max(1, maxEdgeWeight)}
          value={minEdgeWeight}
          onChange={(event) => onMinEdgeWeightChange(Number(event.target.value))}
        />
      </div>

      <div className="sidebar-info">{infoContent}</div>
    </aside>
  );
}
