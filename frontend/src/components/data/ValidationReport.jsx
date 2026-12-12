import "./DataComponents.css";

const STAGE_LABELS = {
  parse: "File read",
  standardize: "Standardized",
  compatibility: "Columns match",
  validation: "Schema validation",
  duplicates: "Duplicates",
  quality: "Quality score",
};

function percent(value) {
  if (value === null || value === undefined) {
    return "—";
  }

  return `${Math.round(value * 100)}%`;
}

// Shows the report produced by the backend contribution pipeline.
function ValidationReport({ report }) {
  if (!report) {
    return null;
  }

  const summary = report.summary || {};
  const quality = report.quality;
  const compatibility = report.compatibility;
  const rowErrors = report.row_errors || [];

  return (
    <div className="cm-report">
      {report.errors?.length > 0 && (
        <div className="cm-alert cm-alert--error">
          {report.errors.join(" ")}
        </div>
      )}

      {report.stages?.length > 0 && (
        <div className="cm-stages">
          {report.stages.map((stage) => (
            <span
              key={stage.name}
              className={`cm-stage cm-stage--${stage.status}`}
              title={stage.status}
            >
              {STAGE_LABELS[stage.name] || stage.name}
            </span>
          ))}
        </div>
      )}

      <div className="cm-stats">
        <div className="cm-stat">
          <span>Rows submitted</span>
          <strong>{summary.total_records ?? 0}</strong>
        </div>

        <div className="cm-stat cm-stat--good">
          <span>Valid rows</span>
          <strong>{summary.valid_records ?? 0}</strong>
        </div>

        <div
          className={`cm-stat ${
            summary.invalid_records ? "cm-stat--bad" : ""
          }`}
        >
          <span>Invalid rows</span>
          <strong>{summary.invalid_records ?? 0}</strong>
        </div>

        <div className="cm-stat">
          <span>Duplicates</span>
          <strong>{summary.duplicate_records ?? 0}</strong>
        </div>

        <div className="cm-stat">
          <span>Quality score</span>
          <strong>{quality ? percent(quality.quality_score) : "—"}</strong>
        </div>
      </div>

      {quality && (
        <p className="cm-muted">
          Validity {percent(quality.validity_rate)} · Completeness{" "}
          {percent(quality.completeness_rate)} · Duplicate rate{" "}
          {percent(quality.duplicate_rate)}
        </p>
      )}

      {compatibility && (
        <>
          <h3 className="cm-section-title">Column check</h3>

          {compatibility.missing_required_columns?.length > 0 && (
            <div>
              <span className="cm-muted">Missing required columns</span>
              <div className="cm-chips">
                {compatibility.missing_required_columns.map((column) => (
                  <span key={column} className="cm-chip cm-chip--missing">
                    {column}
                  </span>
                ))}
              </div>
            </div>
          )}

          {compatibility.missing_optional_columns?.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <span className="cm-muted">Optional columns not provided</span>
              <div className="cm-chips">
                {compatibility.missing_optional_columns.map((column) => (
                  <span key={column} className="cm-chip">
                    {column}
                  </span>
                ))}
              </div>
            </div>
          )}

          {compatibility.extra_columns?.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <span className="cm-muted">
                Extra columns (ignored)
              </span>
              <div className="cm-chips">
                {compatibility.extra_columns.map((column) => (
                  <span key={column} className="cm-chip cm-chip--extra">
                    {column}
                  </span>
                ))}
              </div>
            </div>
          )}

          {compatibility.compatible &&
            !compatibility.missing_optional_columns?.length &&
            !compatibility.extra_columns?.length && (
              <p className="cm-muted">
                All schema columns were found.
              </p>
            )}
        </>
      )}

      {rowErrors.length > 0 && (
        <>
          <h3 className="cm-section-title">
            Row errors
            {report.row_errors_truncated && " (first 200 shown)"}
          </h3>

          <div className="cm-table-wrap cm-table--scroll">
            <table className="cm-table">
              <thead>
                <tr>
                  <th>Row</th>
                  <th>Field</th>
                  <th>Value</th>
                  <th>Problem</th>
                </tr>
              </thead>

              <tbody>
                {rowErrors.map((error, index) => (
                  <tr key={`${error.row}-${error.field}-${index}`}>
                    <td>{error.row}</td>
                    <td>{error.field}</td>
                    <td
                      className={
                        error.value === null
                          ? "cm-table__empty-cell"
                          : undefined
                      }
                    >
                      {error.value === null ? "empty" : error.value}
                    </td>
                    <td>{error.error}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

export default ValidationReport;
