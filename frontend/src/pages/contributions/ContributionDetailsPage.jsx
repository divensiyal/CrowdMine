import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { getContribution } from "../../services/api/contributions";
import { getContributionReport } from "../../services/api/aiValidation";

import LoadingSpinner from "../../components/common/LoadingSpinner";
import ErrorState from "../../components/common/ErrorState";
import FindingsList from "../../components/validation/FindingsList";
import StatusBadge from "../../components/validation/StatusBadge";
import ValidationSummary from "../../components/validation/ValidationSummary";
import VALIDATOR_NAMES from "../../components/validation/validatorNames";

import "./ContributionDetailsPage.css";

function ContributionDetailsPage() {
  const { id } = useParams();

  const [contribution, setContribution] = useState(null);

  // The saved AI validation report; null if there is none (for example
  // contributions uploaded before automatic checking existed).
  const [report, setReport] = useState(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function loadContribution() {
      try {
        setLoading(true);
        setError("");

        const response = await getContribution(id);

        setContribution(response);

        try {
          setReport(await getContributionReport(id));
        } catch (reportError) {
          if (reportError.status !== 404) {
            console.error(
              "Failed to load validation report:",
              reportError
            );
          }
          setReport(null);
        }
      } catch (error) {
        console.error(
          "Failed to load contribution:",
          error
        );

        setError(
          error.message ||
            "Unable to load contribution."
        );
      } finally {
        setLoading(false);
      }
    }

    loadContribution();
  }, [id]);

  if (loading) {
    return <LoadingSpinner />;
  }

  if (error) {
    return <ErrorState message={error} />;
  }

  if (!contribution) {
    return (
      <ErrorState message="Contribution could not be found." />
    );
  }

  return (
    <div className="contribution-details-page">
      <div className="contribution-details-header">
        <Link
          to="/contributions"
          className="contribution-details-back"
        >
          ← Back to Contributions
        </Link>

        <p className="contribution-details-eyebrow">
          Contribution
        </p>

        <h1>
          {contribution.file_name ||
            "Unnamed Contribution"}
        </h1>

        <p className="contribution-details-description">
          Details and processing status for your submitted
          dataset.
        </p>
      </div>

      <section className="contribution-details-card">
        <div className="contribution-details-card-header">
          <div>
            <h2>Contribution Details</h2>
            <p>
              Information recorded for this submission.
            </p>
          </div>

          <StatusBadge status={contribution.status} />
        </div>

        <div className="contribution-details-grid">
          <div className="contribution-details-item">
            <span>Contribution ID</span>
            <strong>
              #{contribution.id}
            </strong>
          </div>

          <div className="contribution-details-item">
            <span>Request ID</span>
            <strong>
              #{contribution.request_id}
            </strong>
          </div>

          <div className="contribution-details-item">
            <span>File Name</span>
            <strong>
              {contribution.file_name ||
                "Not provided"}
            </strong>
          </div>

          <div className="contribution-details-item">
            <span>Status</span>
            <strong>
              <StatusBadge status={contribution.status} />
            </strong>
          </div>
        </div>

        {contribution.notes && (
          <div className="contribution-details-notes">
            <span>Notes</span>

            <p>{contribution.notes}</p>
          </div>
        )}
      </section>

      <section className="contribution-details-card">
        <div className="contribution-details-card-header">
          <div>
            <h2>Automatic Check</h2>
            <p>
              Every upload is checked against the
              request's schema and by CrowdMine's AI
              validators.
            </p>
          </div>
        </div>

        {!report ? (
          <p className="contribution-check-empty">
            No automatic check report is available for
            this contribution.
          </p>
        ) : report.report.status === "error" ? (
          <ValidationSummary
            summary={{
              status: report.status,
              reason: report.report.reason,
            }}
          />
        ) : (
          <>
            <ValidationSummary
              summary={{
                ...report.report.summary,
                status: report.status,
                flagged_rows: new Set(
                  report.report.findings
                    .filter((f) => f.status === "fail" || f.status === "review")
                    .map((f) => f.row)
                    .filter((row) => row != null)
                ).size,
                quality_score: report.report.quality?.quality_score,
                validators_applied: report.report.strategies.applied.map(
                  (item) => item.validator
                ),
              }}
            />

            <h3 className="contribution-check-heading">
              Findings
            </h3>

            <FindingsList findings={report.report.findings} />

            <details className="contribution-check-how">
              <summary>How this was checked</summary>

              <ul>
                {report.report.strategies.applied.map((item) => (
                  <li key={item.validator}>
                    <strong>
                      {VALIDATOR_NAMES[item.validator] || item.validator}
                    </strong>{" "}
                    ran: {item.reason}
                  </li>
                ))}

                {report.report.strategies.not_applied.map((item) => (
                  <li key={item.validator}>
                    <strong>
                      {VALIDATOR_NAMES[item.validator] || item.validator}
                    </strong>{" "}
                    skipped: {item.reason}
                  </li>
                ))}

                {report.report.strategies.uncovered_columns.map((item) => (
                  <li key={item.column}>{item.message}</li>
                ))}
              </ul>
            </details>
          </>
        )}
      </section>

      <section className="contribution-details-card">
        <div className="contribution-details-card-header">
          <div>
            <h2>Request</h2>
            <p>
              The CrowdMine request this contribution
              belongs to.
            </p>
          </div>
        </div>

        <div className="contribution-request-summary">
          <span>
            Request #{contribution.request_id}
          </span>

          <Link
            to="/requests"
            className="contribution-request-link"
          >
            View Requests
          </Link>
        </div>
      </section>
    </div>
  );
}

export default ContributionDetailsPage;