type ControlPanelProps = {
  searchQuery: string;
  onSearchQueryChange: (value: string) => void;
  minNodeFrequency: number;
  maxNodeFrequency: number;
  onMinNodeFrequencyChange: (value: number) => void;
  minEdgeWeight: number;
  maxEdgeWeight: number;
  onMinEdgeWeightChange: (value: number) => void;
  onResetFilters: () => void;
};

export default function ControlPanel({
  searchQuery,
  onSearchQueryChange,
  minNodeFrequency,
  maxNodeFrequency,
  onMinNodeFrequencyChange,
  minEdgeWeight,
  maxEdgeWeight,
  onMinEdgeWeightChange,
  onResetFilters,
}: ControlPanelProps) {
  return (
    <section className="panel controls-panel">
      <div className="panel-header">
        <h2>Explore</h2>
        <button className="secondary-button" onClick={onResetFilters}>
          Reset
        </button>
      </div>

      <label className="field">
        <span>Search symptom or CUI</span>
        <input
          type="text"
          value={searchQuery}
          onChange={(event) => onSearchQueryChange(event.target.value)}
          placeholder="Dyspnea, chest pain, C0013404..."
        />
      </label>

      <label className="field">
        <span>Minimum node frequency: {minNodeFrequency}</span>
        <input
          type="range"
          min={1}
          max={Math.max(1, maxNodeFrequency)}
          value={minNodeFrequency}
          onChange={(event) => onMinNodeFrequencyChange(Number(event.target.value))}
        />
      </label>

      <label className="field">
        <span>Minimum edge weight: {minEdgeWeight}</span>
        <input
          type="range"
          min={1}
          max={Math.max(1, maxEdgeWeight)}
          value={minEdgeWeight}
          onChange={(event) => onMinEdgeWeightChange(Number(event.target.value))}
        />
      </label>
    </section>
  );
}
