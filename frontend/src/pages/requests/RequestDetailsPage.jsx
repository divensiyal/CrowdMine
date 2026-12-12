import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  buildRequestDataset,
  closeRequest,
  getRequest,
  getRequestContributions,
  publishRequest,
} from "../../services/api/requests";
import { reviewContribution } from "../../services/api/contributions";

import LoadingSpinner from "../../components/common/LoadingSpinner";
import ErrorState from "../../components/common/ErrorState";
import ProgressBar from "../../components/data/ProgressBar";

import { describeConstraints } from "../../utils/schema";

import "../../components/data/DataComponents.css";
import "./RequestDetailsPage.css";

function formatQuality(score) {
  return score === null || score === undefined
    ? "—"
    : `${Math.round(score * 100)}%`;
}

function ContributionsReview({ requestId, onChange }) {
  const [contributions, setContributions] = useState([]);
  const [filter, setFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const data = await getRequestContributions(requestId);
        setContributions(data);
      } catch (error) {
        setError(error.message || "Unable to load contributions.");
      } finally {
        setLoading(false);
      }
    }

    load();
  }, [requestId]);

  async function handleReview(contributionId, decision) {
    try {
      setBusyId(contributionId);
      setError("");

      const response = await reviewContribution(contributionId, decision);

      setContributions((previous) =>
        previous.map((contribution) =>
          contribution.id === contributionId
            ? { ...contribution, status: response.status }
            : contribution
        )
      );

      onChange?.();
    } catch (error) {
      setError(error.message || "Unable to review the contribution.");
    } finally {
      setBusyId(null);
    }
  }

  const visible =
    filter === "all"
      ? contributions
      : contributions.filter((contribution) => contribution.status === filter);

  const pendingCount = contributions.filter(
    (contribution) => contribution.status === "validated"
  ).length;

  return (
    <section className="cm-card">
      <div className="cm-card__header">
        <div>
          <h2>Contributions received</h2>
          <p>
            {pendingCount > 0
              ? `${pendingCount} waiting for your review.`
              : "Review what contributors have sent."}
          </p>
        </div>

        <select
          className="cm-input"
          style={{ width: "auto" }}
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="all">All</option>
          <option value="validated">Awaiting review</option>
          <option value="accepted">Accepted</option>
          <option value="rejected">Rejected</option>
          <option value="invalid">Invalid</option>
        </select>
      </div>

      {error && <div className="cm-alert cm-alert--error">{error}</div>}

      {loading ? (
        <p className="cm-muted">Loading contributions…</p>
      ) : visible.length === 0 ? (
        <p className="cm-muted">No contributions to show.</p>
      ) : (
        <div className="cm-table-wrap">
          <table className="cm-table">
            <thead>
              <tr>
                <th>Contributor</th>
                <th>Submission</th>
                <th>Valid rows</th>
                <th>Quality</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>

            <tbody>
              {visible.map((contribution) => (
                <tr key={contribution.id}>
                  <td>{contribution.contributor_username}</td>

                  <td>
                    <Link to={`/contributions/${contribution.id}`}>
                      {contribution.file_name ||
                        `Contribution #${contribution.id}`}
                    </Link>
                  </td>

                  <td>
                    {contribution.valid_records ?? 0} /{" "}
                    {contribution.total_records ?? 0}
                  </td>

                  <td>{formatQuality(contribution.quality_score)}</td>

                  <td>
                    <span
                      className={`cm-status cm-status--${contribution.status}`}
                    >
                      {contribution.status === "validated"
                        ? "awaiting review"
                        : contribution.status}
                    </span>
                  </td>

                  <td>
                    {["validated", "accepted", "rejected"].includes(
                      contribution.status
                    ) && (
                      <div className="cm-actions">
                        {contribution.status !== "accepted" && (
                          <button
                            type="button"
                            className="cm-button cm-button--success cm-button--small"
                            disabled={busyId === contribution.id}
                            onClick={() =>
                              handleReview(contribution.id, "accept")
                            }
                          >
                            Accept
                          </button>
                        )}

                        {contribution.status !== "rejected" && (
                          <button
                            type="button"
                            className="cm-button cm-button--danger cm-button--small"
                            disabled={busyId === contribution.id}
                            onClick={() =>
                              handleReview(contribution.id, "reject")
                            }
                          >
                            Reject
                          </button>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function RequestDetailsPage() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [request, setRequest] = useState(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [isUpdatingStatus, setIsUpdatingStatus] = useState(false);
  const [isBuilding, setIsBuilding] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  function reloadRequest() {
    setReloadKey((key) => key + 1);
  }

  useEffect(() => {
    async function loadRequest() {
      try {
        const data = await getRequest(id);
        setError("");
        setRequest(data);
      } catch (error) {
        console.error("Failed to load request:", error);
        setError(error.message || "Unable to load request.");
      } finally {
        setLoading(false);
      }
    }

    loadRequest();
  }, [id, reloadKey]);

  async function changeStatus(action) {
    try {
      setIsUpdatingStatus(true);
      setError("");

      if (action === "publish") {
        await publishRequest(id);
      } else {
        await closeRequest(id);
      }

      reloadRequest();
    } catch (error) {
      console.error(`Failed to ${action} request:`, error);
      setError(error.message || `Unable to ${action} the request.`);
    } finally {
      setIsUpdatingStatus(false);
    }
  }

  async function handleBuildDataset() {
    try {
      setIsBuilding(true);
      setError("");

      const response = await buildRequestDataset(id);

      navigate(`/datasets/${response.dataset_id}`, {
        state: {
          notice: `${response.message} ${response.record_count} records from ${response.contributions_used} contribution(s); ${response.skipped_duplicates} duplicate(s) skipped.`,
        },
      });
    } catch (error) {
      console.error("Failed to build dataset:", error);
      setError(error.message || "Unable to build the dataset.");
    } finally {
      setIsBuilding(false);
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

  const schema = request.schema || [];
  const isOwner = request.is_owner;
  const progress = request.progress;

  return (
    <div className="request-details-page">
      <div className="request-details-header">
        <div>
          <Link to="/requests" className="request-details-back">
            ← Back to Requests
          </Link>

          <p className="request-details-eyebrow">
            Data Request
            {!isOwner && request.owner_username
              ? ` · by ${request.owner_username}`
              : ""}
          </p>

          <h1>{request.title}</h1>

          <p className="request-details-description">
            {request.description || "No description provided."}
          </p>

          <div className="request-details-actions">
            {isOwner && request.status === "draft" && (
              <>
                <Link
                  to={`/requests/${id}/edit`}
                  className="request-edit-button"
                >
                  Edit Request
                </Link>

                {schema.length === 0 && (
                  <Link
                    to={`/requests/create/schema?requestId=${id}`}
                    className="request-edit-button"
                  >
                    Add Schema Fields
                  </Link>
                )}

                <button
                  type="button"
                  className="request-publish-button"
                  onClick={() => changeStatus("publish")}
                  disabled={isUpdatingStatus || schema.length === 0}
                  title={
                    schema.length === 0
                      ? "Add at least one schema field first"
                      : undefined
                  }
                >
                  {isUpdatingStatus ? "Publishing..." : "Publish Request"}
                </button>
              </>
            )}

            {isOwner && request.status !== "draft" && (
              <Link
                to={`/requests/${id}/edit`}
                className="request-edit-button"
              >
                Edit Details
              </Link>
            )}

            {isOwner && request.status === "published" && (
              <button
                type="button"
                className="request-close-button"
                onClick={() => changeStatus("close")}
                disabled={isUpdatingStatus}
              >
                {isUpdatingStatus ? "Closing..." : "Close Request"}
              </button>
            )}

            {request.status === "published" && (
              <Link
                to={`/requests/${id}/contribute`}
                className="request-contribute-button"
              >
                Contribute Data
              </Link>
            )}

            {isOwner && request.status !== "draft" && (
              <button
                type="button"
                className="request-publish-button"
                onClick={handleBuildDataset}
                disabled={isBuilding || !progress?.accepted_contributions}
                title={
                  progress?.accepted_contributions
                    ? undefined
                    : "Accept at least one contribution first"
                }
              >
                {isBuilding
                  ? "Building..."
                  : request.dataset_id
                    ? "Rebuild Dataset"
                    : "Build Dataset"}
              </button>
            )}

            {request.dataset_id && isOwner && (
              <Link
                to={`/datasets/${request.dataset_id}`}
                className="request-edit-button"
              >
                View Dataset
              </Link>
            )}
          </div>
        </div>
      </div>

      {error && <p className="create-request-error">{error}</p>}

      <div className="request-details-grid">
        <div className="request-details-card">
          <span>Status</span>
          <strong className="request-details-status">
            {request.status}
          </strong>
        </div>

        <div className="request-details-card">
          <span>Contributions</span>
          <strong>{progress?.total_contributions ?? 0}</strong>
        </div>

        <div className="request-details-card">
          <span>Contributors</span>
          <strong>{progress?.contributors ?? 0}</strong>
        </div>
      </div>

      {request.status !== "draft" && <ProgressBar progress={progress} />}

      {isOwner && request.status !== "draft" && (
        <ContributionsReview requestId={id} onChange={reloadRequest} />
      )}

      <section className="request-schema-section">
        <div className="request-section-header">
          <div>
            <h2>Data Schema</h2>
            <p>Fields required for each contribution.</p>
          </div>
        </div>

        {schema.length === 0 ? (
          <div className="request-schema-empty">
            No schema fields have been added.
          </div>
        ) : (
          <div className="request-schema-table">
            <div className="schema-table-header schema-table-header--wide">
              <span>Field Name</span>
              <span>Data Type</span>
              <span>Required</span>
              <span>Rules</span>
            </div>

            {schema.map((field) => (
              <div
                className="schema-table-row schema-table-row--wide"
                key={field.id}
              >
                <span>
                  {field.field_name}
                  {field.description && (
                    <small className="schema-table-description">
                      {field.description}
                    </small>
                  )}
                </span>
                <span>{field.data_type}</span>
                <span>{field.is_required ? "Yes" : "No"}</span>
                <span>{describeConstraints(field) || "—"}</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export default RequestDetailsPage;
