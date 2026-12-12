import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { getRequest } from "../../services/api/requests";
import { uploadContributionFile } from "../../services/api/uploads";
import { submitFormContribution } from "../../services/api/contributions";

import LoadingSpinner from "../../components/common/LoadingSpinner";
import ErrorState from "../../components/common/ErrorState";
import ProgressBar from "../../components/data/ProgressBar";
import ValidationReport from "../../components/data/ValidationReport";

import {
  buildCsvTemplate,
  canonicalType,
  describeConstraints,
  downloadTextFile,
  inputTypeFor,
} from "../../utils/schema";

import "../../components/data/DataComponents.css";
import "./ContributePage.css";

const ACCEPTED_FILES = ".csv,.tsv,.xlsx,.json";

function emptyRow(fields) {
  return Object.fromEntries(
    fields.map((field) => [field.field_name, ""])
  );
}

function FormFieldInput({ field, value, onChange }) {
  const type = canonicalType(field.data_type);

  if (field.allowed_values?.length) {
    return (
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Select…</option>
        {field.allowed_values.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
    );
  }

  if (type === "boolean") {
    return (
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Select…</option>
        <option value="true">Yes</option>
        <option value="false">No</option>
      </select>
    );
  }

  return (
    <input
      type={inputTypeFor(field)}
      value={value}
      step={type === "number" ? "any" : undefined}
      onChange={(e) => onChange(e.target.value)}
      placeholder={field.description || field.field_name}
    />
  );
}

function ContributePage() {
  const { id } = useParams();

  const [request, setRequest] = useState(null);
  const [schemaFields, setSchemaFields] = useState([]);

  const [mode, setMode] = useState("upload");
  const [selectedFile, setSelectedFile] = useState(null);
  const [rows, setRows] = useState([]);
  const [notes, setNotes] = useState("");

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  useEffect(() => {
    async function loadContributionRequest() {
      try {
        setLoading(true);
        setError("");

        const requestData = await getRequest(id);
        const fields = requestData.schema || [];

        setRequest(requestData);
        setSchemaFields(fields);
        setRows([emptyRow(fields)]);
      } catch (error) {
        console.error("Failed to load contribution request:", error);

        setError(
          error.message || "Unable to load this contribution request."
        );
      } finally {
        setLoading(false);
      }
    }

    loadContributionRequest();
  }, [id]);

  function handleFileChange(event) {
    const file = event.target.files?.[0];

    setError("");
    setResult(null);
    setSelectedFile(file || null);
  }

  function updateCell(rowIndex, fieldName, value) {
    setRows((previous) =>
      previous.map((row, index) =>
        index === rowIndex ? { ...row, [fieldName]: value } : row
      )
    );
  }

  function addRow() {
    setRows((previous) => [...previous, emptyRow(schemaFields)]);
  }

  function removeRow(rowIndex) {
    setRows((previous) => previous.filter((_, index) => index !== rowIndex));
  }

  function downloadTemplate() {
    const safeTitle = (request?.title || "crowdmine")
      .replace(/[^a-z0-9]+/gi, "_")
      .replace(/^_|_$/g, "")
      .toLowerCase();

    downloadTextFile(
      buildCsvTemplate(schemaFields),
      `${safeTitle || "crowdmine"}_template.csv`
    );
  }

  async function handleSubmit(event) {
    event.preventDefault();

    setError("");
    setResult(null);

    try {
      setSubmitting(true);

      let response;

      if (mode === "upload") {
        if (!selectedFile) {
          setError("Please select a file to upload.");
          return;
        }

        response = await uploadContributionFile(
          Number(id),
          selectedFile,
          notes
        );
      } else {
        // Drop rows the contributor left completely empty.
        const filledRows = rows
          .map((row) =>
            Object.fromEntries(
              Object.entries(row).map(([key, value]) => [
                key,
                value === "" ? null : value,
              ])
            )
          )
          .filter((row) => Object.values(row).some((value) => value !== null));

        if (filledRows.length === 0) {
          setError("Fill in at least one record.");
          return;
        }

        response = await submitFormContribution(id, filledRows, notes);
      }

      setResult(response);

      if (response.validation?.valid) {
        setSelectedFile(null);
        setRows([emptyRow(schemaFields)]);
        setNotes("");
      }
    } catch (error) {
      console.error("Contribution failed:", error);

      setError(error.message || "Unable to submit your contribution.");
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return <LoadingSpinner />;
  }

  if (error && !request) {
    return <ErrorState message={error} />;
  }

  if (!request) {
    return <ErrorState message="Request could not be found." />;
  }

  const acceptingContributions = request.status === "published";

  return (
    <div className="contribute-page">
      <div className="contribute-header">
        <Link to={`/requests/${id}`} className="contribute-back">
          ← Back to Request
        </Link>

        <p className="contribute-eyebrow">Contribution</p>

        <h1>{request.title}</h1>

        <p className="contribute-description">
          {request.description ||
            "Provide the requested dataset for this request."}
        </p>

        {request.owner_username && (
          <p className="cm-muted" style={{ marginTop: 8 }}>
            Requested by {request.owner_username}
          </p>
        )}
      </div>

      <ProgressBar progress={request.progress} />

      {!acceptingContributions && (
        <div className="cm-alert cm-alert--info">
          This request is {request.status} and is not accepting
          contributions right now.
        </div>
      )}

      {error && <div className="contribute-error">{error}</div>}

      {result && (
        <section className="cm-card">
          <div className="cm-card__header">
            <div>
              <h2>
                {result.validation?.valid
                  ? "Contribution received"
                  : "Contribution needs fixes"}
              </h2>
              <p>
                {result.validation?.valid
                  ? "Valid rows are now waiting for the requester's review."
                  : "No rows could be accepted. Fix the issues below and try again."}
              </p>
            </div>

            <span className={`cm-status cm-status--${result.status}`}>
              {result.status}
            </span>
          </div>

          <ValidationReport report={result.validation} />

          <div className="cm-actions" style={{ marginTop: 18 }}>
            <Link
              to={`/contributions/${result.contribution_id}`}
              className="cm-button cm-button--secondary"
            >
              View contribution #{result.contribution_id}
            </Link>
          </div>
        </section>
      )}

      <form className="contribute-form" onSubmit={handleSubmit}>
        <section className="contribute-card">
          <div className="cm-card__header">
            <div>
              <h2>Required Data</h2>
              <p>Each record needs these fields.</p>
            </div>

            {schemaFields.length > 0 && (
              <button
                type="button"
                className="cm-button cm-button--secondary cm-button--small"
                onClick={downloadTemplate}
              >
                ↓ CSV template
              </button>
            )}
          </div>

          {schemaFields.length === 0 ? (
            <div className="contribute-empty">
              No schema fields have been defined for this request.
            </div>
          ) : (
            <div className="contribute-schema-list">
              {schemaFields.map((field) => (
                <div
                  className="contribute-schema-item"
                  key={field.id || field.field_name}
                >
                  <div>
                    <strong>{field.field_name}</strong>

                    {field.description && <p>{field.description}</p>}

                    {describeConstraints(field) && (
                      <p className="cm-muted">{describeConstraints(field)}</p>
                    )}
                  </div>

                  <div className="contribute-schema-meta">
                    <span>{field.data_type}</span>
                    {field.is_required && <span>Required</span>}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {acceptingContributions && schemaFields.length > 0 && (
          <section className="contribute-card">
            <div className="cm-tabs" role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={mode === "upload"}
                className={`cm-tab ${mode === "upload" ? "cm-tab--active" : ""}`}
                onClick={() => setMode("upload")}
              >
                Upload file
              </button>

              <button
                type="button"
                role="tab"
                aria-selected={mode === "form"}
                className={`cm-tab ${mode === "form" ? "cm-tab--active" : ""}`}
                onClick={() => setMode("form")}
              >
                Fill in form
              </button>
            </div>

            {mode === "upload" ? (
              <>
                <label
                  htmlFor="contribution-file"
                  className="contribute-upload-area"
                >
                  <span className="contribute-upload-icon">↑</span>

                  <strong>
                    {selectedFile ? selectedFile.name : "Choose a dataset file"}
                  </strong>

                  <span>
                    {selectedFile
                      ? `${(selectedFile.size / 1024).toFixed(1)} KB`
                      : "CSV, TSV, Excel (.xlsx) or JSON · up to 50 MB"}
                  </span>
                </label>

                <input
                  id="contribution-file"
                  type="file"
                  accept={ACCEPTED_FILES}
                  className="contribute-file-input"
                  onChange={handleFileChange}
                />

                <p className="cm-muted" style={{ marginTop: 10 }}>
                  Column names are matched to the schema ignoring case,
                  spaces, underscores and dashes. Extra columns are ignored.
                </p>
              </>
            ) : (
              <div className="contribute-form-rows">
                {rows.map((row, rowIndex) => (
                  <div className="contribute-form-row" key={rowIndex}>
                    <div className="contribute-form-row__header">
                      <strong>Record {rowIndex + 1}</strong>

                      {rows.length > 1 && (
                        <button
                          type="button"
                          className="cm-button cm-button--danger cm-button--small"
                          onClick={() => removeRow(rowIndex)}
                        >
                          Remove
                        </button>
                      )}
                    </div>

                    <div className="contribute-form-grid">
                      {schemaFields.map((field) => (
                        <div className="cm-field" key={field.field_name}>
                          <label>
                            {field.field_name}
                            {field.is_required && (
                              <span className="contribute-required"> *</span>
                            )}
                          </label>

                          <FormFieldInput
                            field={field}
                            value={row[field.field_name] ?? ""}
                            onChange={(value) =>
                              updateCell(rowIndex, field.field_name, value)
                            }
                          />
                        </div>
                      ))}
                    </div>
                  </div>
                ))}

                <button
                  type="button"
                  className="cm-button cm-button--secondary"
                  onClick={addRow}
                >
                  + Add another record
                </button>
              </div>
            )}

            <div className="cm-field" style={{ marginTop: 20 }}>
              <label htmlFor="contribution-notes">Notes (optional)</label>
              <textarea
                id="contribution-notes"
                rows="2"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Where the data came from, anything the requester should know…"
              />
            </div>
          </section>
        )}

        <div className="contribute-actions">
          <Link to={`/requests/${id}`} className="contribute-cancel">
            Cancel
          </Link>

          {acceptingContributions && schemaFields.length > 0 && (
            <button
              type="submit"
              className="contribute-submit"
              disabled={submitting || (mode === "upload" && !selectedFile)}
            >
              {submitting
                ? "Validating..."
                : mode === "upload"
                  ? "Upload Contribution"
                  : "Submit Records"}
            </button>
          )}
        </div>
      </form>
    </div>
  );
}

export default ContributePage;
