import { useState } from "react";
import { useNavigate } from "react-router-dom";

import "./discovery.css";

function SearchIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <circle cx="11" cy="11" r="7" />
      <path d="m20 20-3.5-3.5" />
    </svg>
  );
}

// Searches published requests, public datasets and users; results open
// on the /search page.
function SearchBar({ initial = "", size = "medium", placeholder }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState(initial);

  function submit(event) {
    event.preventDefault();
    const words = query.trim();
    if (words) {
      navigate(`/search?q=${encodeURIComponent(words)}`);
    }
  }

  return (
    <form className={`search-bar search-bar--${size}`} role="search" onSubmit={submit}>
      <span className="search-bar__icon">
        <SearchIcon />
      </span>
      <input
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder={placeholder || "Search requests, datasets and people"}
        aria-label="Search CrowdMine"
      />
      {size === "large" && (
        <button type="submit" className="search-bar__button">
          Search
        </button>
      )}
    </form>
  );
}

export default SearchBar;
