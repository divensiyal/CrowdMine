import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import {
  deleteDataset,
  downloadDataset,
  getDataset,
  grantDatasetAccess,
  previewDataset,
  revokeDatasetAccess,
} from "../../services/api/datasets";

import LoadingSpinner from "../../components/common/LoadingSpinner";
import ErrorState from "../../components/common/ErrorState";
import DataTable from "../../components/data/DataTable";

import "../../components/data/DataComponents.css";
import "./DatasetDetailsPage.css";

const DOWNLOAD_FORMATS = [
  { format: "csv", label: "CSV" },
  { format: "xlsx", label: "Excel" },
  { format: "json", label: "JSON" },
];

function AccessManager({ dataset, onChange }) {
  const [username, setUsername] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function handleGrant(event) {
    event.preventDefault();

    if (!username.trim()) {
      return;
    }

    try {
      setBusy(true);
      setError("");

      await grantDatasetAccess(dataset.id, username);

      setUsername("");
      onChange();
    } catch (error) {
      setError(error.message || "Unable to grant access.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke(userId) {
    try {
      setBusy(true);
      setError("");

      await revokeDatasetAccess(dataset.id, userId);
      onChange();
    } catch (error) {
      setError(error.message || "Unable to revoke access.");
    } finally {
      setBusy(false);
    }
  }

  const accessList = dataset.access_list || [];

  return (
    <section className="dataset-details-card">
      <div className="dataset-details-card-header">
        <div>
          <h2>Shared with</h2>
          <p>People who can view and download this restricted dataset.</p>
        </div>
      </div>

      {error && <div className="cm-alert cm-alert--error">{error}</div>}

      <form className="cm-inline-form" onSubmit={handleGrant}>
        <input
          className="cm-input"
          placeholder="Username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />

        <button
          type="submit"
          className="cm-button"
          disabled={busy || !username.trim()}
        >
          Grant access
        </button>
      </form>

      {accessList.length === 0 ? (
        <p className="cm-muted" style={{ marginTop: 14 }}>
          Nobody else has access yet.
        </p>
      ) : (
        <div className="dataset-access-list">
          {accessList.map((access) => (
            <div className="dataset-access-item" key={access.user_id}>
              <span>{access.username}</span>

              <button
                type="button"
                className="cm-button cm-button--danger cm-button--small"
                disabled={busy}
                onClick={() => handleRevoke(access.user_id)}
              >
                Revoke
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function DatasetDetailsPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  const [dataset, setDataset] = useState(null);
  const [preview, setPreview] = useState(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");

  const [isDeleting, setIsDeleting] = useState(false);
  const [downloading, setDownloading] = useState("");

  const notice = location.state?.notice;

  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    async function loadDataset() {
      try {
        const response = await getDataset(id);
        const previewData = response.has_data
          ? await previewDataset(id, 50)
          : null;

        setError("");
        setDataset(response);
        setPreview(previewData);
      } catch (error) {
        console.error("Failed to load dataset:", error);
        setError(error.message || "Unable to load dataset.");
      } finally {
        setLoading(false);
      }
    }

    loadDataset();
  }, [id, reloadKey]);

  async function handleDelete() {
    const confirmed = window.confirm(
      "Are you sure you want to delete this dataset?"
    );

    if (!confirmed) {
      return;
    }

    try {
      setIsDeleting(true);
      setActionError("");

      await deleteDataset(id);
      navigate("/datasets");
    } catch (error) {
      console.error("Failed to delete dataset:", error);
      setActionError(error.message || "Unable to delete the dataset.");
      setIsDeleting(false);
    }
  }

  async function handleDownload(format) {
    try {
      setDownloading(format);
      setActionError("");

      await downloadDataset(id, format);
    } catch (error) {
      setActionError(error.message || "Unable to download the dataset.");
    } finally {
      setDownloading("");
    }
  }

  if (loading) {
    return <LoadingSpinner />;
  }

  if (error) {
    return <ErrorState message={error} />;
  }

  if (!dataset) {
    return <ErrorState message="Dataset could not be found." />;
  }

  return (
    <div className="dataset-details-page">
      <div className="dataset-details-header">
        <Link to="/datasets" className="dataset-details-back">
          ← Back to Datasets
        </Link>

        <div className="dataset-details-title-row">
          <div>
            <p className="dataset-details-eyebrow">
              Dataset
              {!dataset.is_owner && dataset.owner_username
                ? ` · by ${dataset.owner_username}`
                : ""}
            </p>

            <h1>{dataset.title}</h1>

            <p className="dataset-details-description">
              {dataset.description || "No description provided."}
            </p>
          </div>

          <span
            className={`dataset-details-visibility dataset-details-visibility--${dataset.visibility}`}
          >
            {dataset.visibility}
          </span>
        </div>
      </div>

      {notice && <div className="cm-alert cm-alert--success">{notice}</div>}

      {actionError && (
        <div className="cm-alert cm-alert--error">{actionError}</div>
      )}

      <section className="dataset-details-card">
        <div className="dataset-details-card-header">
          <div>
            <h2>Dataset Information</h2>
            <p>Basic information about this dataset.</p>
          </div>
        </div>

        <div className="dataset-details-grid">
          <div className="dataset-details-item">
            <span>Records</span>
            <strong>{dataset.record_count ?? 0}</strong>
          </div>

          <div className="dataset-details-item">
            <span>Quality score</span>
            <strong>
              {dataset.quality_score === null ||
              dataset.quality_score === undefined
                ? "—"
                : `${Math.round(dataset.quality_score * 100)}%`}
            </strong>
          </div>

          <div className="dataset-details-item">
            <span>Status</span>
            <strong>{dataset.status || "Not specified"}</strong>
          </div>

          <div className="dataset-details-item">
            <span>Source request</span>
            <strong>
              {dataset.request_id ? (
                <Link to={`/requests/${dataset.request_id}`}>
                  #{dataset.request_id}
                </Link>
              ) : (
                "Not linked"
              )}
            </strong>
          </div>
        </div>
      </section>

      <section className="dataset-details-card">
        <div className="dataset-details-card-header">
          <div>
            <h2>Data</h2>
            <p>
              {dataset.has_data
                ? `Showing ${preview?.showing ?? 0} of ${preview?.total_records ?? 0} records.`
                : "No data has been generated for this dataset yet."}
            </p>
          </div>

          {dataset.has_data && (
            <div className="cm-actions">
              {DOWNLOAD_FORMATS.map(({ format, label }) => (
                <button
                  key={format}
                  type="button"
                  className="cm-button cm-button--secondary cm-button--small"
                  disabled={Boolean(downloading)}
                  onClick={() => handleDownload(format)}
                >
                  {downloading === format ? "Preparing…" : `↓ ${label}`}
                </button>
              ))}
            </div>
          )}
        </div>

        {dataset.has_data ? (
          <DataTable columns={preview?.columns} rows={preview?.rows} />
        ) : (
          <p className="dataset-details-note">
            Datasets are generated from accepted contributions. Open the
            source request and use <strong>Build Dataset</strong>.
          </p>
        )}
      </section>

      {dataset.is_owner && dataset.visibility === "restricted" && (
        <AccessManager
          dataset={dataset}
          onChange={() => setReloadKey((key) => key + 1)}
        />
      )}

      {dataset.is_owner && (
        <section className="dataset-details-card">
          <div className="dataset-details-card-header">
            <div>
              <h2>Manage</h2>
              <p>Change details and visibility, or delete the dataset.</p>
            </div>
          </div>

          <div className="dataset-details-actions">
            <Link to={`/datasets/${id}/edit`} className="dataset-edit-button">
              Edit Dataset
            </Link>

            <button
              type="button"
              className="dataset-delete-button"
              onClick={handleDelete}
              disabled={isDeleting}
            >
              {isDeleting ? "Deleting..." : "Delete Dataset"}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}

export default DatasetDetailsPage;
