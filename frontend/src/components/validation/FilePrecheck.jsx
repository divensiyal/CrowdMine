import { AlertIcon, CheckIcon, SparklesIcon } from "../common/Icons";
import { checkLabel } from "./checkLabels";

import "./FilePrecheck.css";

const SHOWN = 5;

function place(finding) {
  return finding.row != null ? `Row ${finding.row}` : "Whole file";
}

// The comment that pops up under the upload area as soon as a file is
// chosen, showing what the AI validation found before anything is
// uploaded.
function FilePrecheck({ precheck, onChooseAnother, onUploadAnyway, onDismiss, uploading }) {
  if (!precheck) {
    return null;
  }

  if (precheck.state === "checking") {
    return (
      <div className="file-precheck file-precheck--checking" role="status">
        <span className="file-precheck__arrow" />
        <span className="file-precheck__spinner" aria-hidden="true" />
        <div>
          <strong>AI is checking your file…</strong>
          <p>Looking for typos, unusual values, broken images and more.</p>
        </div>
      </div>
    );
  }

  if (precheck.state === "error") {
    return (
      <div className="file-precheck file-precheck--fail" role="alert">
        <span className="file-precheck__arrow" />
        <div className="file-precheck__body">
          <strong className="file-precheck__title">
            <AlertIcon size={16} />
            Could not check this file
          </strong>
          <p>{precheck.error}</p>
        </div>
      </div>
    );
  }

  const result = precheck.result;

  if (result.status === "invalid") {
    return (
      <div className="file-precheck file-precheck--fail" role="alert">
        <span className="file-precheck__arrow" />
        <div className="file-precheck__body">
          <strong className="file-precheck__title">
            <AlertIcon size={16} />
            This file can&rsquo;t be used
          </strong>
          <ul className="file-precheck__list">
            {result.errors.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
          <div className="file-precheck__actions">
            <button type="button" className="file-precheck__primary" onClick={onChooseAnother}>
              Choose another file
            </button>
          </div>
        </div>
      </div>
    );
  }

  // Findings about a specific row or image first, whole-file notes after.
  const findings = [...(result.findings || [])].sort(
    (a, b) => (a.row == null) - (b.row == null)
  );

  if (findings.length === 0) {
    return (
      <div className="file-precheck file-precheck--ok" role="status">
        <span className="file-precheck__arrow" />
        <div className="file-precheck__body">
          <strong className="file-precheck__title">
            <CheckIcon size={16} />
            Looks good, nothing flagged
          </strong>
          <p>
            {result.summary?.total_rows ?? 0} rows checked by the
            schema rules and {result.summary?.validators_applied?.length || 0} AI
            validators. Ready to upload.
          </p>
        </div>
      </div>
    );
  }

  const problems = findings.filter((finding) => finding.status === "fail").length;
  const total = result.findings_total ?? findings.length;

  return (
    <div
      className={`file-precheck ${problems ? "file-precheck--fail" : "file-precheck--review"}`}
      role="alert"
    >
      <span className="file-precheck__arrow" />

      <div className="file-precheck__body">
        <div className="file-precheck__header">
          <strong className="file-precheck__title">
            {problems ? <AlertIcon size={16} /> : <SparklesIcon size={16} />}
            {total} possible {total === 1 ? "problem" : "problems"} found
          </strong>

          <button type="button" className="file-precheck__close" onClick={onDismiss} aria-label="Dismiss">
            ×
          </button>
        </div>

        <p className="file-precheck__intro">
          The AI validation looked at {result.summary?.total_rows ?? "?"}{" "}
          {result.summary?.total_rows === 1 ? "row" : "rows"}
          {result.summary?.reference_images
            ? ` and compared them with ${result.summary.reference_images} images already collected`
            : result.summary?.reference_rows
              ? ` and compared them with ${result.summary.reference_rows} rows already collected`
              : ""}
          . You can still upload; flagged rows go to the requester for review.
        </p>

        <ul className="file-precheck__findings">
          {findings.slice(0, SHOWN).map((finding, index) => (
            <li
              key={`${finding.row}-${finding.check}-${index}`}
              className={`file-precheck__finding file-precheck__finding--${finding.status}`}
            >
              <span className="file-precheck__finding-title">
                {checkLabel(finding.check)}
                <span>{place(finding)}{finding.field ? ` · ${finding.field}` : ""}</span>
              </span>
              <p>{finding.message}</p>
              {finding.recommended_action && (
                <p className="file-precheck__action">{finding.recommended_action}</p>
              )}
            </li>
          ))}
        </ul>

        {total > SHOWN && (
          <p className="file-precheck__more">
            …and {total - SHOWN} more. The full list will be in the report after uploading.
          </p>
        )}

        <div className="file-precheck__actions">
          <button type="button" className="file-precheck__secondary" onClick={onChooseAnother}>
            Choose another file
          </button>
          <button
            type="button"
            className="file-precheck__primary"
            onClick={onUploadAnyway}
            disabled={uploading}
          >
            {uploading ? "Uploading..." : "Upload anyway"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default FilePrecheck;
