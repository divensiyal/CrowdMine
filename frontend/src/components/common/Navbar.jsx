import { NavLink, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

import BrandMark from "./BrandMark";
import SearchBar from "./SearchBar";

import "./Navbar.css";

function Navbar() {
  const { user, logout } = useAuth();
  const { pathname } = useLocation();

  // Contributing to someone's request is part of exploring, not of
  // managing your own requests, although both live under /requests/.
  const contributing = /^\/requests\/\d+\/contribute/.test(pathname);
  const linkClass = (active) => (active ? "navbar__link active" : "navbar__link");

  return (
    <nav className="navbar">
      <div className="navbar__inner">

        {/* Brand */}

        <NavLink
          to="/"
          className="navbar__brand"
        >
          <BrandMark size={30} />
          <span>CrowdMine</span>
        </NavLink>

        <div className="navbar__search">
          <SearchBar size="small" placeholder="Search CrowdMine" />
        </div>


        {/* Navigation */}

        <div className="navbar__links">

          {user ? (
            <>
              <NavLink
                to="/dashboard"
                className="navbar__link"
              >
                Dashboard
              </NavLink>

              <NavLink
                to="/explore"
                className={({ isActive }) => linkClass(isActive || contributing)}
              >
                Explore
              </NavLink>

              <NavLink
                to="/search"
                className="navbar__link navbar__link--search-only"
              >
                Search
              </NavLink>

              <NavLink
                to="/requests"
                className={({ isActive }) => linkClass(isActive && !contributing)}
              >
                My Requests
              </NavLink>

              <NavLink
                to="/contributions"
                className="navbar__link"
              >
                Contributions
              </NavLink>

              <NavLink
                to="/datasets"
                className="navbar__link"
              >
                Datasets
              </NavLink>

              <span className="navbar__divider" aria-hidden="true" />

              <NavLink
                to="/profile"
                className="navbar__profile"
              >
                <span className="navbar__avatar" aria-hidden="true">
                  {user.username?.[0]?.toUpperCase() || "?"}
                </span>
                <span className="navbar__username">
                  {user.username}
                </span>
              </NavLink>

              <button
                type="button"
                className="navbar__logout"
                onClick={logout}
              >
                Logout
              </button>
            </>
          ) : (
            <>
              <NavLink
                to="/search"
                className="navbar__link navbar__link--search-only"
              >
                Search
              </NavLink>

              <NavLink
                to="/login"
                className="navbar__link"
              >
                Login
              </NavLink>

              <NavLink
                to="/register"
                className="navbar__register"
              >
                Get Started
              </NavLink>
            </>
          )}

        </div>
      </div>
    </nav>
  );
}

export default Navbar;
