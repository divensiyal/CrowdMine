import { useState } from "react";

import StatusBadge from "./StatusBadge";

import "./validation.css";

// Readable names for what produced each finding.
const METHOD_NAMES = {
  schema_rules: "Schema rule",
  isolation_forest: "AI: unusual record",
  relationship_model: "AI: broken relationship",
  categorical_anomaly: "AI: categories",
  datetime_anomaly: "AI: dates",
  text_anomaly: "AI: text",
  image_anomaly: "AI: images",
  image_subject: "AI: image content (CLIP)",
  format_anomaly: "AI: format",
  knowledge_priors: "AI: built-in knowledge",
};

const FILTERS = [
  { value: "all", label: "All" },
  { value: "fail", label: "Problems" },
  { value: "review", label: "To review" },
  { value: "warning", label: "Notes" },
];

const PAGE_SIZE = 50;

function findingPlace(finding) {
  if (finding.record != null) {
    return `Record ${finding.record}`;
  }

  if (finding.row != null) {
    return `Row ${finding.row}`;
  }

  return "Whole file";
}

// Every finding from a check, with a status filter. Messages and
// recommended actions come from the backend ready to show as they are.
function FindingsList({ findings = [] }) {
  const [filter, setFilter] = useState("all");
  const [shown, setShown] = useState(PAGE_SIZE);

  const visible = findings.filter(
    (finding) => filter === "all" || finding.status === filter
  );

  if (findings.length === 0) {
    return (
      <p className="findings-empty">
        Nothing was flagged.
      </p>
    );
  }

  return (
    <div className="findings">
      <div className="findings__filters">
        {FILTERS.map((option) => {
          const count =
            option.value === "all"
              ? findings.length
              : findings.filter((f) => f.status === option.value).length;

          return (
            <button
              key={option.value}
              type="button"
              className={
                filter === option.value
                  ? "findings__filter findings__filter--active"
                  : "findings__filter"
              }
              onClick={() => {
                setFilter(option.value);
                setShown(PAGE_SIZE);
              }}
            >
              {option.label} ({count})
            </button>
          );
        })}
      </div>

      <ul className="findings__list">
        {visible.slice(0, shown).map((finding, index) => (
          <li
            key={`${finding.row ?? finding.record ?? "file"}-${finding.check}-${finding.field}-${index}`}
            className="finding"
          >
            <div className="finding__top">
              <StatusBadge status={finding.status} />

              <span className="finding__place">
                {findingPlace(finding)}
                {finding.field ? ` · ${finding.field}` : ""}
              </span>

              {finding.confirmed_by_contributor && (
                <span className="finding__confirmed">✓ Confirmed by contributor</span>
              )}

              <span className="finding__method">
                {METHOD_NAMES[finding.method] || finding.method}
              </span>
            </div>

            <p className="finding__message">{finding.message}</p>

            {finding.recommended_action && (
              <p className="finding__action">
                {finding.recommended_action}
              </p>
            )}
          </li>
        ))}
      </ul>

      {visible.length > shown && (
        <button
          type="button"
          className="findings__more"
          onClick={() => setShown((current) => current + PAGE_SIZE)}
        >
          Show more ({visible.length - shown} left)
        </button>
      )}
    </div>
  );
}

export default FindingsList;
