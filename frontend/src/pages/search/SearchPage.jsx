import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { searchPublic } from "../../services/api/public";

import ErrorState from "../../components/common/ErrorState";
import { DatabaseIcon } from "../../components/common/Icons";
import LoadingSpinner from "../../components/common/LoadingSpinner";
import RequestCard from "../../components/common/RequestCard";
import SearchBar from "../../components/common/SearchBar";

import "../../components/common/discovery.css";
import "./SearchPage.css";

// Search results for published requests, public datasets and users.
// Works without logging in; only public information is shown.
function SearchPage() {
  const [params] = useSearchParams();
  const query = params.get("q") || "";

  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;

    async function runSearch() {
      if (!query) {
        setResults(null);
        return;
      }
      try {
        setLoading(true);
        setError("");
        const data = await searchPublic(query);
        if (current) setResults(data);
      } catch (searchError) {
        if (current) setError(searchError.message || "Search failed.");
      } finally {
        if (current) setLoading(false);
      }
    }

    runSearch();
    return () => {
      current = false;
    };
  }, [query]);

  const counts = results
    ? {
        requests: results.requests.length,
        datasets: results.datasets.length,
        users: results.users.length,
      }
    : null;
  const nothing = counts && !counts.requests && !counts.datasets && !counts.users;

  return (
    <div className="discovery-page search-page">
      <header className="discovery-header">
        <p className="discovery-eyebrow">Search</p>
        <h1>{query ? <>Results for &ldquo;{query}&rdquo;</> : "Search CrowdMine"}</h1>
        <div className="search-page__bar">
          <SearchBar key={query} initial={query} size="large" />
        </div>
      </header>

      {error && <ErrorState message={error} />}
      {loading && <LoadingSpinner />}

      {!loading && nothing && (
        <div className="discovery-empty">
          <strong>Nothing found</strong>
          No published requests, public datasets or people match &ldquo;{query}&rdquo;.
        </div>
      )}

      {!loading && results && counts.requests > 0 && (
        <section className="search-section">
          <h2>Requests <span>{counts.requests}</span></h2>
          <div className="request-grid">
            {results.requests.map((request) => (
              <RequestCard key={request.id} request={request} />
            ))}
          </div>
        </section>
      )}

      {!loading && results && counts.datasets > 0 && (
        <section className="search-section">
          <h2>Public datasets <span>{counts.datasets}</span></h2>
          <div className="search-list">
            {results.datasets.map((dataset) => (
              <Link key={dataset.id} to={`/datasets/${dataset.id}`} className="search-row">
                <span className="search-row__icon"><DatabaseIcon /></span>
                <div>
                  <strong>{dataset.title}</strong>
                  <p>
                    {dataset.record_count} records
                    {dataset.quality_score != null && ` · quality ${Math.round(dataset.quality_score * 100)} / 100`}
                    {dataset.owner_username && ` · by ${dataset.owner_username}`}
                  </p>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}

      {!loading && results && counts.users > 0 && (
        <section className="search-section">
          <h2>People <span>{counts.users}</span></h2>
          <div className="search-list">
            {results.users.map((user) => (
              <Link key={user.username} to={`/users/${user.username}`} className="search-row">
                <span className="search-row__avatar">{user.username[0].toUpperCase()}</span>
                <div>
                  <strong>{user.username}</strong>
                  <p>
                    {user.published_requests} published{" "}
                    {user.published_requests === 1 ? "request" : "requests"}
                    {user.joined && ` · joined ${new Date(user.joined).toLocaleDateString()}`}
                  </p>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

export default SearchPage;
