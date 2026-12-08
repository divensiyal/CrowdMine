import { useEffect, useState } from "react";

import { discoverRequests } from "../../services/api/requests";
import { getCategories } from "../../services/api/public";
import { CATEGORIES } from "../../constants/categories";

import ErrorState from "../../components/common/ErrorState";
import LoadingSpinner from "../../components/common/LoadingSpinner";
import RequestCard from "../../components/common/RequestCard";

import "../../components/common/discovery.css";
import "./ExplorePage.css";

// Wait this long after typing before searching.
const SEARCH_DELAY_MS = 350;

// Other people's published requests, searchable and filtered by category.
function ExplorePage() {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");

  const [requests, setRequests] = useState([]);
  const [counts, setCounts] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function loadCounts() {
      try {
        const categories = await getCategories();
        setCounts(Object.fromEntries(categories.map((c) => [c.name, c.published_requests])));
      } catch {
        setCounts({});
      }
    }

    loadCounts();
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => setSearch(query.trim()), SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    let current = true;

    async function loadRequests() {
      try {
        setLoading(true);
        setError("");
        const data = await discoverRequests({ q: search, category });
        if (current) setRequests(data || []);
      } catch (loadError) {
        if (current) setError(loadError.message || "Unable to load requests.");
      } finally {
        if (current) setLoading(false);
      }
    }

    loadRequests();
    return () => {
      current = false;
    };
  }, [search, category]);

  const total = Object.values(counts).reduce((sum, value) => sum + value, 0);

  return (
    <div className="discovery-page explore-page">
      <header className="discovery-header explore-header">
        <div>
          <p className="discovery-eyebrow">Explore</p>
          <h1>Requests from the community</h1>
          <p>
            Find datasets other people are collecting and contribute your data.
            Every contribution is checked by CrowdMine&rsquo;s AI validation.
          </p>
        </div>

        <div className="explore-search">
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search by title or description"
            aria-label="Search requests"
          />
        </div>
      </header>

      <div className="explore-chips" role="tablist" aria-label="Categories">
        <button
          type="button"
          role="tab"
          aria-selected={category === ""}
          className={category === "" ? "explore-chip explore-chip--active" : "explore-chip"}
          onClick={() => setCategory("")}
        >
          All categories
          <span>{total}</span>
        </button>

        {CATEGORIES.map(({ name, color, soft }) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={category === name}
            className={category === name ? "explore-chip explore-chip--active" : "explore-chip"}
            style={category === name ? { background: color, borderColor: color } : undefined}
            onClick={() => setCategory(category === name ? "" : name)}
          >
            <span className="explore-chip__dot" style={{ background: category === name ? soft : color }} />
            {name}
            <span>{counts[name] ?? 0}</span>
          </button>
        ))}
      </div>

      {error ? (
        <ErrorState message={error} />
      ) : loading ? (
        <LoadingSpinner />
      ) : requests.length === 0 ? (
        <div className="discovery-empty">
          <strong>No requests found</strong>
          {search || category
            ? "Try other words or another category."
            : "There are no published requests from other people yet."}
        </div>
      ) : (
        <>
          <p className="explore-count">
            {requests.length} {requests.length === 1 ? "request" : "requests"}
            {category && ` in ${category}`}
            {search && ` matching “${search}”`}
          </p>
          <div className="request-grid">
            {requests.map((request) => (
              <RequestCard key={request.id} request={request} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}

export default ExplorePage;
