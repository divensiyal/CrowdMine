import { Link } from "react-router-dom";

import CategoryBadge from "./CategoryBadge";
import { ArrowRightIcon, DatabaseIcon, UploadIcon, UsersIcon } from "./Icons";

import "./discovery.css";

// A published request as shown on Explore, Search and profile pages.
function RequestCard({ request, showContribute = true }) {
  const fields = request.field_count ?? request.schema?.length ?? 0;

  return (
    <article className="request-tile">
      <div className="request-tile__top">
        <CategoryBadge name={request.category} />
        {request.owner_username && (
          <Link to={`/users/${request.owner_username}`} className="request-tile__owner">
            <span className="request-tile__avatar" aria-hidden="true">
              {request.owner_username[0].toUpperCase()}
            </span>
            {request.owner_username}
          </Link>
        )}
      </div>

      <h3>{request.title}</h3>
      <p className="request-tile__description">
        {request.description || "No description provided."}
      </p>

      <dl className="request-tile__meta">
        <div>
          <DatabaseIcon size={15} />
          <dt>Fields</dt>
          <dd>{fields}</dd>
        </div>
        <div>
          <UploadIcon size={15} />
          <dt>Contributions</dt>
          <dd>{request.contribution_count ?? 0}</dd>
        </div>
        <div>
          <UsersIcon size={15} />
          <dt>Target</dt>
          <dd>{request.target_records}</dd>
        </div>
      </dl>

      {showContribute && (
        <Link to={`/requests/${request.id}/contribute`} className="request-tile__action">
          Contribute data
          <ArrowRightIcon size={16} />
        </Link>
      )}
    </article>
  );
}

export default RequestCard;
