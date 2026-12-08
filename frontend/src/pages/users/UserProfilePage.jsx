import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { getPublicProfile } from "../../services/api/public";

import ErrorState from "../../components/common/ErrorState";
import { DatabaseIcon } from "../../components/common/Icons";
import LoadingSpinner from "../../components/common/LoadingSpinner";
import RequestCard from "../../components/common/RequestCard";

import "../../components/common/discovery.css";
import "../search/SearchPage.css";
import "./UserProfilePage.css";

// Someone's public profile: their published requests and public datasets.
function UserProfilePage() {
  const { username } = useParams();

  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function loadProfile() {
      try {
        setLoading(true);
        setError("");
        setProfile(await getPublicProfile(username));
      } catch (loadError) {
        setError(loadError.status === 404 ? "This user does not exist." : loadError.message);
      } finally {
        setLoading(false);
      }
    }

    loadProfile();
  }, [username]);

  if (loading) return <LoadingSpinner />;
  if (error) return <ErrorState message={error} />;

  return (
    <div className="discovery-page user-profile">
      <header className="user-profile__header">
        <span className="user-profile__avatar">{profile.username[0].toUpperCase()}</span>
        <div>
          <h1>{profile.username}</h1>
          <p>
            Joined {profile.joined ? new Date(profile.joined).toLocaleDateString() : "recently"}
          </p>
        </div>
        <dl className="user-profile__stats">
          <div>
            <dt>Published requests</dt>
            <dd>{profile.requests.length}</dd>
          </div>
          <div>
            <dt>Public datasets</dt>
            <dd>{profile.datasets.length}</dd>
          </div>
          <div>
            <dt>Contributions</dt>
            <dd>{profile.contribution_count}</dd>
          </div>
        </dl>
      </header>

      <section className="search-section">
        <h2>Published requests <span>{profile.requests.length}</span></h2>
        {profile.requests.length === 0 ? (
          <div className="discovery-empty">No published requests yet.</div>
        ) : (
          <div className="request-grid">
            {profile.requests.map((request) => (
              <RequestCard key={request.id} request={request} />
            ))}
          </div>
        )}
      </section>

      <section className="search-section">
        <h2>Public datasets <span>{profile.datasets.length}</span></h2>
        {profile.datasets.length === 0 ? (
          <div className="discovery-empty">No public datasets yet.</div>
        ) : (
          <div className="search-list">
            {profile.datasets.map((dataset) => (
              <Link key={dataset.id} to={`/datasets/${dataset.id}`} className="search-row">
                <span className="search-row__icon"><DatabaseIcon /></span>
                <div>
                  <strong>{dataset.title}</strong>
                  <p>{dataset.record_count} records</p>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export default UserProfilePage;
