import { useEffect, useMemo, useState } from "react";

import {
  decideFlaggedEntries,
  downloadCleanData,
  getFlaggedEntries,
  getFlaggedImageUrl,
  removeAllFlaggedEntries,
} from "../../services/api/aiValidation";
import { checkLabel } from "./checkLabels";

import "./FlaggedEntries.css";

const FILTERS = [
  { value: "pending", label: "To decide" },
  { value: "removed", label: "Removed" },
  { value: "kept", label: "Kept" },
  { value: "all", label: "All" },
];

const PAGE_SIZE = 30;

const entryKey = (entry) => `${entry.contribution_id}:${entry.row}`;

function matchesFilter(entry, filter) {
  if (filter === "all") return true;
  if (filter === "pending") return entry.decision == null;
  return entry.decision === filter;
}

// Fields named in a finding ("monthly_spend vs monthly_income"), so they
// can be highlighted in the entry's values.
function flaggedFields(entry) {
  const names = new Set();
  entry.findings.forEach((finding) => {
    String(finding.field || "")
      .split(/ vs | by | \+ |, /)
      .forEach((name) => name.trim() && names.add(name.trim()));
  });
  return names;
}

function EntryImage({ requestId, entry }) {
  const [url, setUrl] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = null;
    let cancelled = false;

    getFlaggedImageUrl(requestId, entry.contribution_id, entry.row)
      .then((objectUrl) => {
        current = objectUrl;
        if (cancelled) URL.revokeObjectURL(objectUrl);
        else setUrl(objectUrl);
      })
      .catch(() => !cancelled && setFailed(true));

    return () => {
      cancelled = true;
      if (current) URL.revokeObjectURL(current);
    };
  }, [requestId, entry.contribution_id, entry.row]);

  if (failed) {
    return <div className="flagged-entry__image flagged-entry__image--missing">Image unavailable</div>;
  }

  return url ? (
    <img
      className="flagged-entry__image"
      src={url}
      alt={entry.image || "Flagged image"}
      onError={() => setFailed(true)}
    />
  ) : (
    <div className="flagged-entry__image flagged-entry__image--loading" />
  );
}

function EntryCard({ requestId, entry, selected, busy, onSelect, onDecide }) {
  const highlighted = flaggedFields(entry);
  const values = entry.values ? Object.entries(entry.values) : [];

  return (
    <article
      className={[
        "flagged-entry",
        `flagged-entry--${entry.status}`,
        entry.decision && `flagged-entry--${entry.decision}`,
      ].filter(Boolean).join(" ")}
    >
      <label className="flagged-entry__select">
        <input
          type="checkbox"
          checked={selected}
          onChange={(event) => onSelect(entry, event.target.checked)}
          aria-label={`Select row ${entry.row} of ${entry.file_name || "contribution"}`}
        />
      </label>

      {entry.image && entry.row > 0 && (
        entry.findings.some((finding) => finding.check === "image_missing") ? (
          <div className="flagged-entry__image flagged-entry__image--missing">Not in the ZIP</div>
        ) : (
          <EntryImage requestId={requestId} entry={entry} />
        )
      )}

      <div className="flagged-entry__body">
        <header className="flagged-entry__header">
          <span className={`flagged-entry__status flagged-entry__status--${entry.status}`}>
            {entry.status === "fail" ? "Problem" : "To review"}
          </span>
          <strong>{entry.whole_file ? "Whole file" : `Row ${entry.row}`}</strong>
          <span className="flagged-entry__source">
            {entry.file_name || `Contribution #${entry.contribution_id}`}
            {entry.contributor && ` · by ${entry.contributor}`}
          </span>
          {entry.confirmed_by_contributor && (
            <span className="flagged-entry__confirmed">✓ Contributor says it’s correct</span>
          )}
        </header>

        <ul className="flagged-entry__reasons">
          {entry.findings.map((finding, index) => (
            <li key={`${finding.check}-${index}`}>
              <strong>{checkLabel(finding.check)}:</strong> {finding.message}
            </li>
          ))}
        </ul>

        {values.length > 0 && (
          <dl className="flagged-entry__values">
            {values.map(([name, value]) => (
              <div
                key={name}
                className={highlighted.has(name) ? "flagged-entry__value flagged-entry__value--flagged" : "flagged-entry__value"}
              >
                <dt>{name}</dt>
                <dd>{value === "" ? <em>empty</em> : value}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>

      <div className="flagged-entry__actions">
        {entry.decision ? (
          <>
            <span className={`flagged-entry__decision flagged-entry__decision--${entry.decision}`}>
              {entry.decision === "removed" ? "Removed" : "Kept"}
            </span>
            <button type="button" className="flagged-button" disabled={busy} onClick={() => onDecide([entry], null)}>
              Undo
            </button>
          </>
        ) : (
          <>
            <button type="button" className="flagged-button" disabled={busy} onClick={() => onDecide([entry], "kept")}>
              Keep
            </button>
            <button
              type="button"
              className="flagged-button flagged-button--danger"
              disabled={busy}
              onClick={() => onDecide([entry], "removed")}
            >
              Remove
            </button>
          </>
        )}
      </div>
    </article>
  );
}

// The request owner's review of everything the automatic check flagged.
// Removed entries are left out of the clean data download and out of what
// the AI learns from; nothing is deleted, so every decision can be undone.
function FlaggedEntries({ requestId }) {
  const [data, setData] = useState(null);
  const [hidden, setHidden] = useState(false);
  const [filter, setFilter] = useState("pending");
  const [selected, setSelected] = useState(new Set());
  const [shown, setShown] = useState(PAGE_SIZE);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  function showLoadError(loadError) {
    // Only the request owner can review; others simply don't see this.
    if (loadError.status === 403) setHidden(true);
    else setError(loadError.message || "Unable to load flagged entries.");
  }

  useEffect(() => {
    let cancelled = false;
    getFlaggedEntries(requestId)
      .then((result) => !cancelled && setData(result))
      .catch((loadError) => !cancelled && showLoadError(loadError));
    return () => {
      cancelled = true;
    };
  }, [requestId]);

  const entries = useMemo(() => data?.entries || [], [data]);
  const visible = useMemo(() => entries.filter((entry) => matchesFilter(entry, filter)), [entries, filter]);
  const selectedEntries = visible.filter((entry) => selected.has(entryKey(entry)));

  if (hidden) return null;

  async function decide(chosen, decision) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await decideFlaggedEntries(
        requestId,
        chosen.map((entry) => ({ contribution_id: entry.contribution_id, row: entry.row, decision }))
      );
      const keys = new Set(chosen.map(entryKey));
      setData((previous) => {
        const updated = previous.entries.map((entry) =>
          keys.has(entryKey(entry)) ? { ...entry, decision } : entry
        );
        return { ...previous, entries: updated, counts: countsOf(updated) };
      });
      setSelected(new Set());
    } catch (decideError) {
      setError(decideError.message || "Unable to save the decision.");
    } finally {
      setBusy(false);
    }
  }

  async function removeAllPending() {
    const pending = entries.filter((entry) => entry.decision == null).length;
    if (
      !window.confirm(
        `Remove all ${pending} flagged entries you haven't decided on? They will be left out of the clean data. You can undo this for any entry.`
      )
    ) {
      return;
    }

    setBusy(true);
    setError("");
    try {
      const result = await removeAllFlaggedEntries(requestId);
      setData(await getFlaggedEntries(requestId));
      setSelected(new Set());
      setNotice(`${result.removed} flagged ${result.removed === 1 ? "entry was" : "entries were"} removed.`);
    } catch (removeError) {
      setError(removeError.message || "Unable to remove the entries.");
    } finally {
      setBusy(false);
    }
  }

  async function download() {
    setError("");
    try {
      await downloadCleanData(requestId);
    } catch (downloadError) {
      setError(downloadError.message || "Unable to download the data.");
    }
  }

  function select(entry, checked) {
    setSelected((previous) => {
      const next = new Set(previous);
      if (checked) next.add(entryKey(entry));
      else next.delete(entryKey(entry));
      return next;
    });
  }

  function selectAllShown(checked) {
    setSelected(checked ? new Set(visible.slice(0, shown).map(entryKey)) : new Set());
  }

  const counts = data?.counts || { total: 0, pending: 0, removed: 0, kept: 0 };
  const page = visible.slice(0, shown);

  return (
    <section className="request-schema-section flagged-entries">
      <div className="flagged-entries__top">
        <div className="request-section-header">
          <h2>Flagged entries</h2>
          <p>
            Rows and images the automatic check flagged in contributions. Remove the
            ones that are wrong, keep the ones that are fine. Removed entries are left
            out of your clean data and of what the AI learns from. Nothing is
            deleted, so you can undo any decision.
          </p>
        </div>

        <div className="flagged-entries__toolbar">
          <button type="button" className="flagged-button" onClick={download} disabled={busy}>
            Download clean data
          </button>
          <button
            type="button"
            className="flagged-button flagged-button--danger-solid"
            onClick={removeAllPending}
            disabled={busy || counts.pending === 0}
          >
            Remove all flagged ({counts.pending})
          </button>
        </div>
      </div>

      {error && <p className="flagged-entries__error">{error}</p>}
      {notice && <p className="flagged-entries__notice">{notice}</p>}

      {!data && !error && <p className="flagged-entries__empty">Loading flagged entries…</p>}

      {data && counts.total === 0 && (
        <p className="flagged-entries__empty">Nothing has been flagged in this request’s contributions.</p>
      )}

      {data && counts.total > 0 && (
        <>
          <div className="flagged-entries__filters" role="tablist">
            {FILTERS.map((option) => (
              <button
                key={option.value}
                type="button"
                role="tab"
                aria-selected={filter === option.value}
                className={filter === option.value ? "flagged-filter flagged-filter--active" : "flagged-filter"}
                onClick={() => {
                  setFilter(option.value);
                  setSelected(new Set());
                  setShown(PAGE_SIZE);
                }}
              >
                {option.label} ({option.value === "all" ? counts.total : counts[option.value]})
              </button>
            ))}
          </div>

          {visible.length > 0 && (
            <div className="flagged-entries__bulk">
              <label>
                <input
                  type="checkbox"
                  checked={page.length > 0 && page.every((entry) => selected.has(entryKey(entry)))}
                  onChange={(event) => selectAllShown(event.target.checked)}
                />
                Select all shown
              </label>

              {selectedEntries.length > 0 && (
                <>
                  <span>{selectedEntries.length} selected</span>
                  <button type="button" className="flagged-button" disabled={busy} onClick={() => decide(selectedEntries, "kept")}>
                    Keep selected
                  </button>
                  <button
                    type="button"
                    className="flagged-button flagged-button--danger"
                    disabled={busy}
                    onClick={() => decide(selectedEntries, "removed")}
                  >
                    Remove selected
                  </button>
                  {filter !== "pending" && (
                    <button type="button" className="flagged-button" disabled={busy} onClick={() => decide(selectedEntries, null)}>
                      Undo selected
                    </button>
                  )}
                </>
              )}
            </div>
          )}

          {visible.length === 0 ? (
            <p className="flagged-entries__empty">
              {filter === "pending" ? "All flagged entries have been decided." : "No entries here."}
            </p>
          ) : (
            <div className="flagged-entries__list">
              {page.map((entry) => (
                <EntryCard
                  key={entryKey(entry)}
                  requestId={requestId}
                  entry={entry}
                  selected={selected.has(entryKey(entry))}
                  busy={busy}
                  onSelect={select}
                  onDecide={decide}
                />
              ))}
            </div>
          )}

          {visible.length > shown && (
            <button type="button" className="flagged-button flagged-entries__more" onClick={() => setShown(shown + PAGE_SIZE)}>
              Show more ({visible.length - shown} left)
            </button>
          )}
        </>
      )}
    </section>
  );
}

function countsOf(entries) {
  return {
    total: entries.length,
    pending: entries.filter((entry) => entry.decision == null).length,
    removed: entries.filter((entry) => entry.decision === "removed").length,
    kept: entries.filter((entry) => entry.decision === "kept").length,
  };
}

export default FlaggedEntries;
