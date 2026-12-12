import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  getContribution,
  reviewContribution,
  withdrawContribution,
} from "../../services/api/contributions";

import LoadingSpinner from "../../components/common/LoadingSpinner";
import ErrorState from "../../components/common/ErrorState";
import DataTable from "../../components/data/DataTable";
import ValidationReport from "../../components/data/ValidationReport";

import "../../components/data/DataComponents.css";
import "./ContributionDetailsPage.css";

const STATUS_HELP = {
  validated: "Passed validation and is waiting for the requester's review.",
  invalid: "Did not pass validation, so it can't be used. See the report below.",
  accepted: "Accepted by the requester and included in the dataset.",
  rejected: "Declined by the requester.",
  uploaded: "Recorded without data.",
};

function formatDate(value) {
  return value ? new Date(value).toLocaleString() : "—";
}

function ContributionDetailsPage() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [contribution, setContribution] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [reviewNotes, setReviewNotes] = useState("");
  const [busy, setBusy] = useState(false);

  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    async function loadContribution() {
      try {
        const response = await getContribution(id);

        setError("");
        setContribution(response);
        setReviewNotes(response.review_notes || "");
      } catch (error) {
        console.error("Failed to load contribution:", error);
        setError(error.message || "Unable to load contribution.");
      } finally {
        setLoading(false);
      }
    }

    loadContribution();
  }, [id, reloadKey]);

  async function handleReview(decision) {
    try {
      setBusy(true);
      setActionError("");

      await reviewContribution(id, decision, reviewNotes);
      setReloadKey((key) => key + 1);
    } catch (error) {
      setActionError(error.message || "Unable to review the contribution.");
    } finally {
      setBusy(false);
    }
  }

  async function handleWithdraw() {
    const confirmed = window.confirm(
      "Withdraw this contribution? Its uploaded data will be deleted."
    );

    if (!confirmed) {
      return;
    }

    try {
      setBusy(true);
      setActionError("");

      await withdrawContribution(id);
      navigate("/contributions");
    } catch (error) {
      setActionError(error.message || "Unable to withdraw the contribution.");
      setBusy(false);
    }
  }

  if (loading) {
    return <LoadingSpinner />;
  }

  if (error) {
    return <ErrorState message={error} />;
  }

  if (!contribution) {
    return <ErrorState message="Contribution could not be found." />;
  }

  const backLink = contribution.is_request_owner
    ? `/requests/${contribution.request_id}`
    : "/contributions";

  return (
    <div className="contribution-details-page">
      <div className="contribution-details-header">
        <Link to={backLink} className="contribution-details-back">
          ←{" "}
          {contribution.is_request_owner
            ? "Back to Request"
            : "Back to Contributions"}
        </Link>

        <p className="contribution-details-eyebrow">
          Contribution #{contribution.id}
        </p>

        <h1>{contribution.file_name || "Unnamed Contribution"}</h1>

        <p className="contribution-details-description">
          For{" "}
          <Link
            to={`/requests/${contribution.request_id}`}
            className="contribution-request-link"
          >
            {contribution.request_title}
          </Link>
          {contribution.is_request_owner &&
            ` · submitted by ${contribution.contributor_username}`}
        </p>
      </div>

      <section className="contribution-details-card">
        <div className="contribution-details-card-header">
          <div>
            <h2>Status</h2>
            <p>{STATUS_HELP[contribution.status] || ""}</p>
          </div>

          <span className={`cm-status cm-status--${contribution.status}`}>
            {contribution.status === "validated"
              ? "awaiting review"
              : contribution.status}
          </span>
        </div>

        <div className="contribution-details-grid">
          <div className="contribution-details-item">
            <span>Source</span>
            <strong>
              {contribution.source === "form" ? "Form entry" : "File upload"}
            </strong>
          </div>

          <div className="contribution-details-item">
            <span>Valid rows</span>
            <strong>
              {contribution.valid_records ?? 0} /{" "}
              {contribution.total_records ?? 0}
            </strong>
          </div>

          <div className="contribution-details-item">
            <span>Quality score</span>
            <strong>
              {contribution.quality_score === null ||
              contribution.quality_score === undefined
                ? "—"
                : `${Math.round(contribution.quality_score * 100)}%`}
            </strong>
          </div>

          <div className="contribution-details-item">
            <span>Submitted</span>
            <strong>{formatDate(contribution.created_at)}</strong>
          </div>
        </div>

        {contribution.notes && (
          <div className="contribution-details-notes">
            <span>Contributor notes</span>
            <p>{contribution.notes}</p>
          </div>
        )}

        {contribution.review_notes && !contribution.can_review && (
          <div className="contribution-details-notes">
            <span>Requester feedback</span>
            <p>{contribution.review_notes}</p>
          </div>
        )}

        {actionError && (
          <div className="cm-alert cm-alert--error" style={{ marginTop: 16 }}>
            {actionError}
          </div>
        )}

        {contribution.can_review && (
          <div className="contribution-review-box">
            <div className="cm-field">
              <label htmlFor="review-notes">Feedback for the contributor</label>
              <textarea
                id="review-notes"
                rows="2"
                value={reviewNotes}
                onChange={(e) => setReviewNotes(e.target.value)}
                placeholder="Optional"
              />
            </div>

            <div className="cm-actions">
              {contribution.status !== "accepted" && (
                <button
                  type="button"
                  className="cm-button cm-button--success"
                  disabled={busy}
                  onClick={() => handleReview("accept")}
                >
                  Accept contribution
                </button>
              )}

              {contribution.status !== "rejected" && (
                <button
                  type="button"
                  className="cm-button cm-button--danger"
                  disabled={busy}
                  onClick={() => handleReview("reject")}
                >
                  Reject
                </button>
              )}
            </div>
          </div>
        )}

        {contribution.is_contributor && contribution.status !== "accepted" && (
          <div className="cm-actions" style={{ marginTop: 18 }}>
            <button
              type="button"
              className="cm-button cm-button--danger cm-button--small"
              disabled={busy}
              onClick={handleWithdraw}
            >
              Withdraw contribution
            </button>
          </div>
        )}
      </section>

      {contribution.report && (
        <section className="contribution-details-card">
          <div className="contribution-details-card-header">
            <div>
              <h2>Validation report</h2>
              <p>How this submission did in the processing pipeline.</p>
            </div>
          </div>

          <ValidationReport report={contribution.report} />
        </section>
      )}

      {contribution.preview?.length > 0 && (
        <section className="contribution-details-card">
          <div className="contribution-details-card-header">
            <div>
              <h2>Clean records</h2>
              <p>
                Valid rows after standardization
                {contribution.valid_records > contribution.preview.length
                  ? ` (first ${contribution.preview.length} of ${contribution.valid_records})`
                  : ""}
                .
              </p>
            </div>
          </div>

          <DataTable
            columns={contribution.columns}
            rows={contribution.preview}
          />
        </section>
      )}
    </div>
  );
}

export default ContributionDetailsPage;
