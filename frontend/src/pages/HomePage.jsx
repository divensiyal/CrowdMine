import { Link } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import SearchBar from "../components/common/SearchBar";
import {
  ArrowRightIcon,
  CalendarIcon,
  DatabaseIcon,
  HashIcon,
  ImageIcon,
  RequestIcon,
  ShapesIcon,
  SparklesIcon,
  TagIcon,
  TextIcon,
  UploadIcon,
} from "../components/common/Icons";

import "./HomePage.css";

const STEPS = [
  {
    icon: RequestIcon,
    title: "Create a request",
    text: "Describe the dataset you need and define its fields, types and limits.",
  },
  {
    icon: UploadIcon,
    title: "Collect contributions",
    text: "Contributors find your request and upload files, images or type records directly.",
  },
  {
    icon: SparklesIcon,
    title: "AI checks every entry",
    text: "Schema rules catch definite errors; AI validators flag anything suspicious, instantly.",
  },
  {
    icon: DatabaseIcon,
    title: "Build trusted datasets",
    text: "Review flagged records in one queue and turn clean contributions into datasets.",
  },
];

const VALIDATORS = [
  {
    icon: HashIcon,
    title: "Numbers",
    text: "Isolation Forest and learned relationships catch extra zeros, wrong units and values that don't fit.",
  },
  {
    icon: TagIcon,
    title: "Categories",
    text: "Spots typos like “Femal” and impossible combinations such as India with USD.",
  },
  {
    icon: CalendarIcon,
    title: "Dates",
    text: "Flags 1900 placeholders, unexpected future dates and end dates before start dates.",
  },
  {
    icon: TextIcon,
    title: "Free text",
    text: "A language model and topic model flag junk text, off-topic entries and copies.",
  },
  {
    icon: ImageIcon,
    title: "Images",
    text: "Detects corrupt, blurred, dark, duplicate or out-of-place images in a set.",
  },
  {
    icon: ShapesIcon,
    title: "Any format",
    text: "Learns each column's usual format, so codes, IDs and phone numbers stay consistent.",
  },
  {
    icon: SparklesIcon,
    title: "Built-in knowledge, from the very first record",
    text: "A pre-trained English language model and common-sense rules for ages, ratings, emails, phone numbers and dates check entries even before any data has been collected.",
    wide: true,
  },
];

function HomePage() {
  const { user } = useAuth();

  return (
    <div className="home-page">

      {/* Hero */}

      <section className="home-hero">
        <div className="home-hero__glow" aria-hidden="true" />

        <div className="home-hero__content">
          <p className="home-pill">
            <SparklesIcon size={16} />
            AI-assisted data validation
          </p>

          <h1>
            Collect data from the crowd.
            <br />
            <span className="home-gradient-text">
              Trust every record.
            </span>
          </h1>

          <p className="home-hero__description">
            CrowdMine connects people who need custom
            datasets with people who can contribute them,
            and checks every contribution with seven AI
            validators the moment it is entered.
          </p>

          <div className="home-hero__actions">
            {user ? (
              <Link to="/dashboard" className="home-primary-button">
                Go to dashboard
                <ArrowRightIcon size={18} />
              </Link>
            ) : (
              <>
                <Link to="/register" className="home-primary-button">
                  Get started free
                  <ArrowRightIcon size={18} />
                </Link>

                <Link to="/login" className="home-secondary-button">
                  Sign in
                </Link>
              </>
            )}
          </div>

          <div className="home-search">
            <SearchBar size="large" placeholder="Search requests, datasets and people" />
          </div>

          <dl className="home-stats">
            <div>
              <dt>AI validators</dt>
              <dd>7</dd>
            </div>
            <div>
              <dt>Datasets tested</dt>
              <dd>13</dd>
            </div>
            <div>
              <dt>F1, AI vs simple checks</dt>
              <dd>0.77 <span>vs 0.48</span></dd>
            </div>
          </dl>
        </div>

        {/* Preview of an instant AI comment */}

        <div className="home-preview" aria-hidden="true">
          <div className="home-preview__window">
            <div className="home-preview__bar">
              <span />
              <span />
              <span />
              <p>Enter records</p>
            </div>

            <div className="home-preview__body">
              <div className="home-preview__row">
                <label>city</label>
                <div className="home-preview__input">Mumbai</div>
              </div>

              <div className="home-preview__row">
                <label>gender</label>
                <div className="home-preview__input home-preview__input--flagged">
                  Femal
                  <span className="home-preview__caret" />
                </div>
              </div>

              <div className="home-preview__bubble">
                <p className="home-preview__bubble-title">
                  <SparklesIcon size={15} />
                  Possible typo
                </p>
                <p>
                  &lsquo;Femal&rsquo; looks like a misspelling of
                  &lsquo;Female&rsquo;, which appears 475 times.
                </p>
                <span className="home-preview__fix">
                  Use &lsquo;Female&rsquo;
                </span>
              </div>

              <div className="home-preview__row">
                <label>monthly_income</label>
                <div className="home-preview__input">52000</div>
              </div>
            </div>
          </div>
        </div>
      </section>


      {/* About */}

      <section className="home-about" id="about">
        <div className="home-about__intro">
          <p className="home-eyebrow">About CrowdMine</p>
          <h2>A marketplace for custom datasets, with quality built in.</h2>
          <p>
            Researchers, students and organisations often need data that
            simply doesn&rsquo;t exist yet: survey answers, labelled text,
            photos, measurements. CrowdMine lets anyone describe the dataset
            they need, and lets the community contribute it. Every record is
            checked by schema rules and seven AI validators the moment it is
            entered, even the very first one, so requesters receive data
            they can trust.
          </p>
        </div>

        <ul className="home-about__points">
          <li>
            <strong>For requesters</strong>
            Define the fields you need, publish your request and review
            contributions in one queue, with problems listed first.
          </li>
          <li>
            <strong>For contributors</strong>
            Find requests by category, upload files or type records, and
            get instant feedback before you submit.
          </li>
          <li>
            <strong>For everyone</strong>
            Search published requests, public datasets and people, and
            reuse datasets that others have shared.
          </li>
        </ul>
      </section>


      {/* How it works */}

      <section className="home-section">
        <div className="home-section__header">
          <p className="home-eyebrow">How it works</p>
          <h2>From request to trusted dataset.</h2>
          <p>
            One structured flow, with validation built in
            at every step.
          </p>
        </div>

        <ol className="home-steps">
          {STEPS.map(({ icon: StepIcon, title, text }, index) => (
            <li key={title} className="home-step">
              <span className="home-step__number">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="home-icon-chip">
                <StepIcon />
              </span>
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </section>


      {/* AI validators */}

      <section className="home-section">
        <div className="home-section__header">
          <p className="home-eyebrow">AI validation</p>
          <h2>Seven validators, chosen for each column.</h2>
          <p>
            CrowdMine works out what each column holds and
            runs only the checks that fit. Findings are
            explained in plain language and marked for
            review, never silently rejected.
          </p>
        </div>

        <div className="home-validators">
          {VALIDATORS.map(({ icon: ValidatorIcon, title, text, wide }) => (
            <article key={title} className={wide ? "home-validator home-validator--wide" : "home-validator"}>
              <span className="home-icon-chip">
                <ValidatorIcon />
              </span>
              <div>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            </article>
          ))}
        </div>
      </section>


      {/* CTA */}

      <section className="home-cta">
        <h2>Have data to collect?</h2>
        <p>
          Create a request in minutes and let CrowdMine
          check every contribution for you.
        </p>
        <Link
          to={user ? "/requests/create" : "/register"}
          className="home-cta__button"
        >
          {user ? "Create a request" : "Create your account"}
          <ArrowRightIcon size={18} />
        </Link>
      </section>

    </div>
  );
}

export default HomePage;
