import "./DataComponents.css";

function ProgressBar({ progress }) {
  if (!progress) {
    return null;
  }

  const percent = Math.min(progress.percent_complete || 0, 100);

  return (
    <div className="cm-progress">
      <div className="cm-progress__labels">
        <span>
          <strong>{progress.accepted_records}</strong> of{" "}
          {progress.target_records} records collected
        </span>
        <span>{percent}%</span>
      </div>

      <div className="cm-progress__track">
        <div
          className="cm-progress__fill"
          style={{ width: `${percent}%` }}
        />
      </div>

      {progress.pending_records > 0 && (
        <p className="cm-progress__pending">
          {progress.pending_records} more record
          {progress.pending_records === 1 ? "" : "s"} waiting for review
        </p>
      )}
    </div>
  );
}

export default ProgressBar;
