import { Link } from "react-router-dom";

import StatusBadge from "./StatusBadge";
import VALIDATOR_NAMES from "./validatorNames";

import "./validation.css";

// Summary of an automatic check: the upload response's ai_validation,
// or a saved report's summary plus quality.
function ValidationSummary({ summary, reportLink }) {
  if (!summary) {
    return null;
  }

  if (summary.status === "invalid" || summary.status === "uploaded") {
    return (
      <div className="validation-summary">
        <div className="validation-summary__top">
          <h3>Automatic check</h3>
          <StatusBadge status={summary.status} />
        </div>

        <p className="validation-summary__reason">
          {summary.reason ||
            "This file could not be checked."}
        </p>
      </div>
    );
  }

  const counts = summary.findings_by_status || {};
  const qualityScore = summary.quality_score;

  return (
    <div className="validation-summary">
      <div className="validation-summary__top">
        <h3>Automatic check</h3>
        <StatusBadge status={summary.status} />
      </div>

      <div className="validation-summary__stats">
        <div>
          <span>Rows checked</span>
          <strong>{summary.total_rows ?? "–"}</strong>
        </div>

        <div>
          <span>Rows flagged</span>
          <strong>{summary.flagged_rows ?? "–"}</strong>
        </div>

        <div>
          <span>Problems</span>
          <strong>{counts.fail || 0}</strong>
        </div>

        <div>
          <span>To review</span>
          <strong>{counts.review || 0}</strong>
        </div>

        <div>
          <span>Quality score</span>
          <strong>
            {qualityScore == null
              ? "–"
              : `${Math.round(qualityScore * 100)} / 100`}
          </strong>
        </div>
      </div>

      {summary.confirmed_findings > 0 && (
        <p className="validation-summary__reason">
          {summary.confirmed_findings} unusual{" "}
          {summary.confirmed_findings === 1 ? "value was" : "values were"} confirmed
          as correct by the contributor.
        </p>
      )}

      {summary.reference_rows > 0 && (
        <p className="validation-summary__reason">
          These rows were compared with {summary.reference_rows} rows
          already collected for this request.
        </p>
      )}

      {summary.validators_applied?.length > 0 && (
        <div className="validation-summary__validators">
          <span>AI checks used:</span>

          {summary.validators_applied.map((name) => (
            <span key={name} className="validation-chip">
              {VALIDATOR_NAMES[name] || name}
            </span>
          ))}
        </div>
      )}

      {reportLink && (
        <Link to={reportLink} className="validation-summary__link">
          View full report →
        </Link>
      )}
    </div>
  );
}

export default ValidationSummary;
