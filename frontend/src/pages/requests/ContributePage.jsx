import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { discoverRequests } from "../../services/api/requests";
import { getSchemaFields } from "../../services/api/schema";
import { uploadContributionFile } from "../../services/api/uploads";
import { precheckFile } from "../../services/api/aiValidation";

import LoadingSpinner from "../../components/common/LoadingSpinner";
import ErrorState from "../../components/common/ErrorState";
import FilePrecheck from "../../components/validation/FilePrecheck";
import RecordEntry from "../../components/validation/RecordEntry";
import ValidationSummary from "../../components/validation/ValidationSummary";

import "./ContributePage.css";

function ContributePage() {
  const { id } = useParams();

  const [request, setRequest] = useState(null);
  const [schemaFields, setSchemaFields] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);

  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);

  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  // "upload" a file, or "enter" records by hand.
  const [mode, setMode] = useState("upload");

  // The AI check of the chosen file, run as soon as it is chosen:
  // { state: "checking" | "done" | "error", result?, error? } or null.
  const [precheck, setPrecheck] = useState(null);
  const latestPrecheck = useRef(0);
  const fileInput = useRef(null);

  useEffect(() => {
    async function loadContributionRequest() {
      try {
        setLoading(true);
        setError("");

        // Get requests available for contribution.
        const requests = await discoverRequests();

        const selectedRequest = requests.find(
          (request) => String(request.id) === String(id)
        );

        if (!selectedRequest) {
          throw new Error(
            "This request is not available for contribution."
          );
        }

        setRequest(selectedRequest);

        // The discover response already carries each request's schema.
        // The separate schema endpoint is only open to the request's
        // owner, so contributors must not depend on it.
        const fields =
          selectedRequest.schema ??
          (await getSchemaFields(Number(id)));

        setSchemaFields(fields || []);
      } catch (error) {
        console.error(
          "Failed to load contribution request:",
          error
        );

        setError(
          error.message ||
            "Unable to load this contribution request."
        );
      } finally {
        setLoading(false);
      }
    }

    loadContributionRequest();
  }, [id]);

  async function handleFileChange(event) {
    const file = event.target.files?.[0];

    setError("");
    setResult(null);

    if (!file) {
      setSelectedFile(null);
      setPrecheck(null);
      return;
    }

    setSelectedFile(file);

    // Check the file straight away, before it is uploaded. Only the
    // newest file's result is shown if the user picks several in a row.
    const checkNumber = ++latestPrecheck.current;
    setPrecheck({ state: "checking" });

    try {
      const precheckResult = await precheckFile(Number(id), file);
      if (checkNumber === latestPrecheck.current) {
        setPrecheck({ state: "done", result: precheckResult });
      }
    } catch (precheckError) {
      if (checkNumber === latestPrecheck.current) {
        setPrecheck({ state: "error", error: precheckError.message });
      }
    }
  }

  function chooseAnotherFile() {
    if (fileInput.current) {
      fileInput.current.value = "";
      fileInput.current.click();
    }
  }

  async function handleSubmit(event) {
    event?.preventDefault();

    if (!selectedFile) {
      setError("Please select a file to upload.");
      return;
    }

    try {
      setUploading(true);
      setError("");
      setResult(null);

      const response = await uploadContributionFile(
        Number(id),
        selectedFile
      );

      setResult(response);
      setPrecheck(null);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (error) {
      console.error(
        "Contribution upload failed:",
        error
      );

      setError(
        error.message ||
          "Unable to upload your contribution."
      );
    } finally {
      setUploading(false);
    }
  }

  // Image fields get a photo picker in each record, next to the
  // record's other fields.
  const canEnterRecords = schemaFields.length > 0;
  const asksForPhotos = schemaFields.some(
    (field) => field.data_type === "image"
  );

  if (loading) {
    return <LoadingSpinner />;
  }

  if (error && !request) {
    return <ErrorState message={error} />;
  }

  if (!request) {
    return (
      <ErrorState message="Request could not be found." />
    );
  }

  return (
    <div className="contribute-page">
      <div className="contribute-header">
        <Link
          to="/requests"
          className="contribute-back"
        >
          ← Back to Requests
        </Link>

        <p className="contribute-eyebrow">
          Contribution
        </p>

        <h1>{request.title}</h1>

        <p className="contribute-description">
          {request.description ||
            "Provide the requested dataset for this request."}
        </p>
      </div>

      {error && (
        <div className="contribute-error">
          {error}
        </div>
      )}

      {result && (
        <div className="contribute-success">
          <strong>
            Contribution uploaded successfully.
          </strong>

          <p>
            Contribution ID:{" "}
            {result.contribution_id}
          </p>

          <p>
            It was checked automatically. Review the
            results below before contributing more.
          </p>
        </div>
      )}

      {result?.ai_validation && (
        <div className="contribute-check">
          <ValidationSummary
            summary={result.ai_validation}
            reportLink={`/contributions/${result.contribution_id}`}
          />
        </div>
      )}

      <div className="contribute-form">
        <section className="contribute-card">
          <div className="contribute-section-header">
            <h2>Required Data</h2>

            <p>
              This request requires the following
              fields in your dataset.
            </p>
          </div>

          {schemaFields.length === 0 ? (
            <div className="contribute-empty">
              No schema fields have been defined
              for this request.
            </div>
          ) : (
            <div className="contribute-schema-list">
              {schemaFields.map((field) => (
                <div
                  className="contribute-schema-item"
                  key={
                    field.id ||
                    field.field_id ||
                    field.field_name
                  }
                >
                  <div>
                    <strong>
                      {field.field_name}
                    </strong>

                    {field.description && (
                      <p>
                        {field.description}
                      </p>
                    )}
                  </div>

                  <div className="contribute-schema-meta">
                    <span>
                      {field.data_type}
                    </span>

                    {field.is_required && (
                      <span>Required</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <div
          className="contribute-tabs"
          role="tablist"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === "upload"}
            className={mode === "upload" ? "contribute-tab contribute-tab--active" : "contribute-tab"}
            onClick={() => setMode("upload")}
          >
            Upload a file
          </button>

          {canEnterRecords && (
            <button
              type="button"
              role="tab"
              aria-selected={mode === "enter"}
              className={mode === "enter" ? "contribute-tab contribute-tab--active" : "contribute-tab"}
              onClick={() => setMode("enter")}
            >
              Enter records
            </button>
          )}
        </div>

        {mode === "enter" && canEnterRecords ? (
          <section className="contribute-card">
            <div className="contribute-section-header">
              <h2>Enter Records</h2>

              <p>
                {asksForPhotos
                  ? "Add one row per photo: choose the photo and type its details. Each photo is checked by the AI as soon as you choose it, and the details as you type."
                  : "Type your records below. Each one is checked against the data already collected for this request as you go, and again when you submit."}
              </p>
            </div>

            <RecordEntry
              requestId={Number(id)}
              schemaFields={schemaFields}
              onSubmitted={(response) => {
                setResult(response);
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
            />
          </section>
        ) : (
      <form
        className="contribute-form"
        onSubmit={handleSubmit}
      >
        <section className="contribute-card">
          <div className="contribute-section-header">
            <h2>Upload Dataset</h2>

            <p>
              Upload a CSV, JSON or text file with the
              requested data, a single image, or a ZIP
              of images (optionally with a CSV listing
              each image's details). The AI checks it
              the moment you choose it.
            </p>
          </div>

          <label
            htmlFor="contribution-file"
            className="contribute-upload-area"
          >
            <span className="contribute-upload-icon">
              ↑
            </span>

            <strong>
              {selectedFile
                ? selectedFile.name
                : "Choose a dataset file"}
            </strong>

            <span>
              {selectedFile
                ? `${(
                    selectedFile.size /
                    1024
                  ).toFixed(1)} KB`
                : "Click here to select your file"}
            </span>
          </label>

          <input
            ref={fileInput}
            id="contribution-file"
            type="file"
            accept=".csv,.json,.txt,.zip,.jpg,.jpeg,.png,.gif,.bmp,.webp,.tif,.tiff"
            className="contribute-file-input"
            onChange={handleFileChange}
          />

          <FilePrecheck
            precheck={precheck}
            uploading={uploading}
            onChooseAnother={chooseAnotherFile}
            onUploadAnyway={() => handleSubmit()}
            onDismiss={() => setPrecheck(null)}
          />
        </section>

        <div className="contribute-actions">
          <Link
            to="/requests"
            className="contribute-cancel"
          >
            Cancel
          </Link>

          <button
            type="submit"
            className="contribute-submit"
            disabled={
              uploading || !selectedFile
            }
          >
            {uploading
              ? "Uploading and checking..."
              : "Upload Contribution"}
          </button>
        </div>
      </form>
        )}
      </div>
    </div>
  );
}

export default ContributePage;