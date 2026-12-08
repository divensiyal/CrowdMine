import "./validation.css";

// Labels for contribution, finding and record statuses.
const LABELS = {
  validated: "Passed checks",
  needs_review: "Needs review",
  invalid: "Invalid file",
  uploaded: "Not checked",
  fail: "Problem",
  review: "Review",
  warning: "Note",
  ok: "Looks fine",
};

function StatusBadge({ status }) {
  const label = LABELS[status] || status;

  return (
    <span className={`validation-badge validation-badge--${status}`}>
      {label}
    </span>
  );
}

export default StatusBadge;
