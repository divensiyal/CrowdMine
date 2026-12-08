import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { AlertIcon, SparklesIcon } from "../common/Icons";
import { checkLabel, isUnusualOnly } from "./checkLabels";

import "./FieldComment.css";

const WIDTH = 340;
const GAP = 10;
const MARGIN = 12;

// Where to draw the comment: under the field if there is room, above it
// otherwise, and always inside the window.
function placement(anchor) {
  const rect = anchor.getBoundingClientRect();
  const left = Math.min(
    Math.max(MARGIN, rect.left),
    window.innerWidth - WIDTH - MARGIN
  );
  const below = window.innerHeight - rect.bottom > 220;

  return {
    left,
    top: below ? rect.bottom + GAP : undefined,
    bottom: below ? undefined : window.innerHeight - rect.top + GAP,
    arrowLeft: Math.min(Math.max(16, rect.left + 20 - left), WIDTH - 24),
    below,
  };
}

// A comment that pops up next to a field the AI validation has flagged.
// It explains the possible mistake and, when there is an obvious fix,
// offers to apply it.
function FieldComment({ anchor, findings, onApply, onConfirm, onClose }) {
  const box = useRef(null);
  const [, setTick] = useState(0);

  // Follow the field when the page scrolls or the window resizes, and
  // close on Escape or a click elsewhere.
  useEffect(() => {
    const redraw = () => setTick((tick) => tick + 1);
    const closeOnEscape = (event) => event.key === "Escape" && onClose();
    const closeOnOutsideClick = (event) => {
      if (!box.current?.contains(event.target) && !anchor.contains(event.target)) {
        onClose();
      }
    };

    window.addEventListener("scroll", redraw, true);
    window.addEventListener("resize", redraw);
    document.addEventListener("keydown", closeOnEscape);
    document.addEventListener("mousedown", closeOnOutsideClick);

    return () => {
      window.removeEventListener("scroll", redraw, true);
      window.removeEventListener("resize", redraw);
      document.removeEventListener("keydown", closeOnEscape);
      document.removeEventListener("mousedown", closeOnOutsideClick);
    };
  }, [anchor, onClose]);

  if (!anchor || !findings?.length) {
    return null;
  }

  const place = placement(anchor);
  const severe = findings.some((finding) => finding.status === "fail");
  const unusual = isUnusualOnly(findings);
  const suggestion = findings.find((finding) => finding.suggestion)?.suggestion;
  const [first, ...others] = findings;

  return createPortal(
    <div
      ref={box}
      role="dialog"
      aria-live="polite"
      aria-label={checkLabel(first.check)}
      className={`field-comment field-comment--${severe ? "fail" : unusual ? "unusual" : "review"} ${
        place.below ? "field-comment--below" : "field-comment--above"
      }`}
      style={{ left: place.left, top: place.top, bottom: place.bottom, width: WIDTH }}
    >
      <span className="field-comment__arrow" style={{ left: place.arrowLeft }} />

      <div className="field-comment__header">
        <span className="field-comment__title">
          {severe ? <AlertIcon size={15} /> : <SparklesIcon size={15} />}
          {unusual ? `${checkLabel(first.check)} · is this correct?` : checkLabel(first.check)}
        </span>

        <button
          type="button"
          className="field-comment__close"
          onClick={onClose}
          aria-label="Dismiss"
        >
          ×
        </button>
      </div>

      <p className="field-comment__message">{first.message}</p>

      {unusual && (
        <p className="field-comment__hint">
          This may well be correct: it is just rare compared with the data
          collected so far. If it is right, confirm it and the requester will
          see that you checked it.
        </p>
      )}

      {others.length > 0 && (
        <ul className="field-comment__more">
          {others.slice(0, 2).map((finding, index) => (
            <li key={`${finding.check}-${index}`}>
              <strong>{checkLabel(finding.check)}:</strong> {finding.message}
            </li>
          ))}
          {others.length > 2 && <li>…and {others.length - 2} more</li>}
        </ul>
      )}

      <div className="field-comment__footer">
        <span className="field-comment__source">
          {first.method === "schema_rules" ? "Schema rule" : "AI validation"}
          {!unusual && ` · ${first.recommended_action}`}
        </span>

        {unusual && onConfirm && (
          <button
            type="button"
            className="field-comment__apply"
            onClick={() => onConfirm(findings.map((finding) => finding.check))}
          >
            Yes, it&rsquo;s correct
          </button>
        )}

        {suggestion && onApply && (
          <button
            type="button"
            className="field-comment__apply"
            onClick={() => onApply(suggestion)}
          >
            Use &lsquo;{suggestion}&rsquo;
          </button>
        )}
      </div>
    </div>,
    document.body
  );
}

export default FieldComment;
