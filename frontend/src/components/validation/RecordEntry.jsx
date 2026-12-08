import { useCallback, useEffect, useRef, useState } from "react";

import { checkRecords, confirmFindings, precheckFile } from "../../services/api/aiValidation";
import { uploadContributionFile } from "../../services/api/uploads";
import { makeZip } from "../../utils/zip";

import FieldComment from "./FieldComment";
import { UNUSUAL_CHECKS } from "./checkLabels";
import FindingsList from "./FindingsList";
import StatusBadge from "./StatusBadge";

import "./validation.css";

// Wait this long after the user stops typing before checking, so the
// backend is not called on every keystroke.
const CHECK_DELAY_MS = 600;

let nextRowKey = 1;

function emptyRecord(fields) {
  const record = { _key: nextRowKey++ };
  fields.forEach((field) => {
    record[field.field_name] = "";
  });
  return record;
}

function hasValues(record, fields) {
  return fields.some(
    (field) => String(record[field.field_name] ?? "").trim() !== ""
  );
}

function toCsv(records, fields) {
  const escape = (value) => {
    const text = String(value ?? "");
    return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  };

  const header = fields.map((field) => escape(field.field_name)).join(",");
  const lines = records.map((record) =>
    fields.map((field) => escape(record[field.field_name])).join(",")
  );

  return [header, ...lines].join("\n") + "\n";
}

// A finding's field can name one column ("gender") or several
// ("monthly_spend vs monthly_income", "income by city").
function fieldsInFinding(finding) {
  return String(finding.field || "")
    .split(/ vs | by | \+ |, /)
    .map((name) => name.trim().toLowerCase());
}

const isImageField = (field) => String(field.data_type).toLowerCase() === "image";

const photoKey = (record, fieldName) => `${record._key}|${fieldName}`;

// Only what is about the photo itself ("not a cow", "blurry"); the
// request's other fields are typed in the same row.
function photoFindings(response) {
  return (response.findings || [])
    .filter((finding) => finding.row != null && finding.check?.startsWith("image_"))
    .map((finding) => ({ ...finding, field: finding.field || "image" }));
}

function safeName(name) {
  return name.replace(/[^A-Za-z0-9._-]+/g, "_").slice(-80) || "photo.jpg";
}

function inputType(field) {
  if (field.data_type === "date") return "date";
  return "text";
}

const cellKey = (row, field) => `${row}:${field}`;

const confirmKey = (record, fieldName) => `${record._key}|${fieldName.toLowerCase()}`;

// What the user sees of a check:
// - "Required value missing" only once they have tried to submit (while
//   typing, the rest of a record is simply not filled in yet);
// - unusual-but-possible findings disappear once the user confirmed the
//   value is correct, until they change it.
function visibleCheck(check, showRequired, records = [], confirmed = {}) {
  if (!check) return check;

  return {
    ...check,
    findings: (check.findings || []).filter((finding) => {
      if (!showRequired && finding.check === "required") return false;
      if (finding.status !== "review" || !UNUSUAL_CHECKS.has(finding.check)) return true;

      const record = records[check.rows[finding.record - 1]];
      if (!record) return true;

      return !fieldsInFinding(finding).some((name) => {
        const entry = confirmed[`${record._key}|${name}`];
        return entry && entry.value === record[entry.field];
      });
    }),
  };
}

function worstStatus(findings) {
  const statuses = new Set(findings.map((finding) => finding.status));
  if (statuses.has("fail")) return "fail";
  if (statuses.has("review")) return "review";
  return "ok";
}

// The flagged findings (fail or review) for one cell, from a check
// result whose "rows" maps record numbers to table rows.
function findingsForCell(check, row, fieldName) {
  if (!check) return [];

  const name = fieldName.toLowerCase();

  return (check.findings || []).filter(
    (finding) =>
      (finding.status === "fail" || finding.status === "review") &&
      check.rows[finding.record - 1] === row &&
      fieldsInFinding(finding).includes(name)
  );
}

// Lets a contributor type records. Shortly after they stop typing, the
// records are checked against the data already collected for the
// request, and a comment pops up on any field that looks wrong. Image
// fields take a photo, which is checked the moment it is chosen. The
// records are submitted through the normal upload (a CSV, or with photos
// a ZIP of the photos and a CSV of the details), where they are checked
// again.
function RecordEntry({ requestId, schemaFields, onSubmitted }) {
  const [records, setRecords] = useState(() => [emptyRecord(schemaFields)]);
  const [check, setCheck] = useState(null);
  const [checking, setChecking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  // The open pop-up comment: { row, field, anchor } or null.
  const [comment, setComment] = useState(null);

  // Becomes true when the user tries to submit; from then on empty
  // required fields are shown, until the records are submitted.
  const [showRequired, setShowRequired] = useState(false);

  // Unusual values the user confirmed are correct:
  // { "<record key>|<field>": { field, value, checks } }.
  const [confirmed, setConfirmed] = useState({});

  // Chosen photos: { "<record key>|<field>": { file, url, checking, findings } }.
  const [photos, setPhotos] = useState({});
  const hasImageFields = schemaFields.some(isImageField);

  const timer = useRef(null);
  const inputs = useRef(new Map());
  // Only the newest check may update the screen.
  const latestCheck = useRef(0);

  useEffect(() => () => clearTimeout(timer.current), []);

  // Free the photo previews when leaving the page.
  const photoUrls = useRef([]);
  useEffect(() => {
    photoUrls.current = Object.values(photos).map((photo) => photo.url);
  }, [photos]);
  useEffect(() => () => photoUrls.current.forEach((url) => URL.revokeObjectURL(url)), []);

  function dropPhotos(keys) {
    setPhotos((previous) => {
      const next = { ...previous };
      keys.forEach((key) => {
        if (next[key]) URL.revokeObjectURL(next[key].url);
        delete next[key];
      });
      return next;
    });
  }

  async function choosePhoto(rowIndex, fieldName, file) {
    if (!file) return;

    const record = records[rowIndex];
    const key = photoKey(record, fieldName);
    dropPhotos([key]);
    setPhotos((previous) => ({
      ...previous,
      [key]: { file, url: URL.createObjectURL(file), checking: true, findings: [] },
    }));
    changeValue(rowIndex, fieldName, file.name, { focus: false });

    let findings = [];
    try {
      findings = photoFindings(await precheckFile(requestId, file));
    } catch (photoError) {
      findings = [{
        check: "image_unreadable", status: "fail", field: fieldName,
        message: photoError.message || "This photo could not be checked.",
        recommended_action: "Choose another photo",
      }];
    }

    setPhotos((previous) =>
      previous[key]?.file === file
        ? { ...previous, [key]: { ...previous[key], checking: false, findings } }
        : previous
    );

    const anchor = inputs.current.get(cellKey(rowIndex, fieldName));
    if (anchor && findings.some((finding) => finding.status === "fail" || finding.status === "review")) {
      setComment({ row: rowIndex, field: fieldName, anchor });
    }
  }

  // Typed-check findings for a cell, plus the photo's own findings.
  function cellFindings(check, rowIndex, fieldName) {
    const typed = findingsForCell(check, rowIndex, fieldName);
    const record = records[rowIndex];
    const photo = record && photos[photoKey(record, fieldName)];
    if (!photo) return typed;

    // Unusual-but-possible photo findings the user confirmed are hidden.
    const entry = confirmed[confirmKey(record, fieldName)];
    const accepted = entry && entry.value === record[fieldName];
    const own = photo.findings.filter(
      (finding) => !(accepted && finding.status === "review" && UNUSUAL_CHECKS.has(finding.check))
    );
    return [...own, ...typed];
  }

  const closeComment = useCallback(() => setComment(null), []);

  function openComment(row, field, result, includeRequired = showRequired, current = records) {
    const anchor = inputs.current.get(cellKey(row, field));
    const visible = visibleCheck(result, includeRequired, current, confirmed);
    if (anchor && findingsForCell(visible, row, field).length > 0) {
      setComment({ row, field, anchor });
    } else {
      setComment((open) =>
        open && open.row === row && open.field === field ? null : open
      );
    }
  }

  async function runCheck(current = records, focus = null) {
    const filled = current
      .map((record, index) => ({ record, index }))
      .filter(({ record }) => hasValues(record, schemaFields));

    if (filled.length === 0) {
      setCheck(null);
      setComment(null);
      return null;
    }

    const checkNumber = ++latestCheck.current;

    try {
      setChecking(true);
      setError("");

      const payload = filled.map(({ record }) => {
        const values = {};
        schemaFields.forEach((field) => {
          values[field.field_name] = record[field.field_name];
        });
        return values;
      });

      const response = await checkRecords(requestId, payload);

      if (checkNumber !== latestCheck.current) {
        return null;
      }

      // rows maps each record number in this check to its table row.
      const result = { ...response, rows: filled.map(({ index }) => index) };
      setCheck(result);

      if (focus) {
        openComment(focus.row, focus.field, result, showRequired, current);
      }

      // Clear the "fill in required fields" message once none are empty.
      if (!result.findings.some((finding) => finding.check === "required")) {
        setError((message) => (message.startsWith("Fill in") ? "" : message));
      }

      return result;
    } catch (checkError) {
      setError(checkError.message || "Unable to check these records.");
      return null;
    } finally {
      if (checkNumber === latestCheck.current) {
        setChecking(false);
      }
    }
  }

  function scheduleCheck(current, focus) {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => runCheck(current, focus), CHECK_DELAY_MS);
  }

  function changeValue(rowIndex, fieldName, value, { immediate = false, focus: keepFocus = true } = {}) {
    const next = records.map((record, index) =>
      index === rowIndex ? { ...record, [fieldName]: value } : record
    );
    setRecords(next);

    // A chosen photo opens its own comment once it has been checked.
    const focus = keepFocus ? { row: rowIndex, field: fieldName } : null;
    if (immediate) {
      clearTimeout(timer.current);
      runCheck(next, focus);
    } else {
      scheduleCheck(next, focus);
    }
  }

  function addRecord() {
    setRecords((previous) => [...previous, emptyRecord(schemaFields)]);
  }

  function removeRecord(rowIndex) {
    dropPhotos(schemaFields.map((field) => photoKey(records[rowIndex], field.field_name)));
    const remaining = records.filter((_, index) => index !== rowIndex);
    const next = remaining.length ? remaining : [emptyRecord(schemaFields)];
    setRecords(next);
    setComment(null);
    scheduleCheck(next, null);
  }

  async function handleSubmit() {
    const filled = records.filter((record) => hasValues(record, schemaFields));

    if (filled.length === 0) {
      setError("Enter at least one record before submitting.");
      return;
    }

    clearTimeout(timer.current);
    setSubmitting(true);
    setError("");
    setComment(null);

    const result = await runCheck(records);
    const missing = (result?.findings || []).filter((finding) => finding.check === "required");

    if (missing.length > 0) {
      setShowRequired(true);
      setSubmitting(false);
      setError(
        `Fill in ${missing.length} required ${missing.length === 1 ? "field" : "fields"} before submitting.`
      );
      const first = missing[0];
      openComment(result.rows[first.record - 1], first.field, result, true);
      return;
    }

    if (Object.values(photos).some((photo) => photo.checking)) {
      setSubmitting(false);
      setError("Wait a moment: a photo is still being checked.");
      return;
    }

    try {
      let file;

      if (hasImageFields) {
        // One ZIP: the photos, and a CSV listing each with its details.
        const entries = [];
        const rows = await Promise.all(filled.map(async (record, index) => {
          const row = { ...record };
          for (const field of schemaFields.filter(isImageField)) {
            const photo = photos[photoKey(record, field.field_name)];
            if (photo) {
              const name = `photos/${index + 1}_${safeName(photo.file.name)}`;
              entries.push({ name, data: new Uint8Array(await photo.file.arrayBuffer()) });
              row[field.field_name] = name;
            } else {
              row[field.field_name] = "";
            }
          }
          return row;
        }));

        entries.push({
          name: "details.csv",
          data: new TextEncoder().encode(toCsv(rows, schemaFields)),
        });
        file = new File([makeZip(entries)], "entered-records.zip", { type: "application/zip" });
      } else {
        file = new File(
          [toCsv(filled, schemaFields)],
          "entered-records.csv",
          { type: "text/csv" }
        );
      }

      const response = await uploadContributionFile(requestId, file);

      // Tell the requester which unusual values were confirmed. Rows are
      // numbered as in the submitted CSV (filled records only).
      const confirmations = [];
      filled.forEach((record, index) => {
        schemaFields.forEach((field) => {
          const entry = confirmed[confirmKey(record, field.field_name)];
          if (entry && entry.value === record[field.field_name]) {
            confirmations.push({ row: index + 1, field: field.field_name, checks: entry.checks });
          }
        });
      });

      if (confirmations.length > 0 && response.contribution_id) {
        try {
          const saved = await confirmFindings(response.contribution_id, confirmations);
          response.ai_validation = { ...response.ai_validation, confirmed_findings: saved.confirmed };
        } catch (confirmError) {
          console.error("Could not save confirmations:", confirmError);
        }
      }

      setRecords([emptyRecord(schemaFields)]);
      setCheck(null);
      setShowRequired(false);
      setConfirmed({});
      dropPhotos(Object.keys(photos));
      onSubmitted?.(response);
    } catch (submitError) {
      setError(submitError.message || "Unable to submit these records.");
    } finally {
      setSubmitting(false);
    }
  }

  // Results of the last check, translated from record numbers to rows.
  const shown = visibleCheck(check, showRequired, records, confirmed);
  const rowStatus = {};
  const findings = [];
  const checkedRows = shown?.rows || [];

  (shown?.records || []).forEach((item) => {
    const row = checkedRows[item.record - 1];
    if (row != null) {
      rowStatus[row] = worstStatus(shown.findings.filter((f) => f.record === item.record));
    }
  });

  // A photo's own findings count towards its row's status.
  records.forEach((record, rowIndex) => {
    const fromPhotos = schemaFields
      .filter(isImageField)
      .flatMap((field) => photos[photoKey(record, field.field_name)]?.findings || []);
    if (fromPhotos.length > 0) {
      rowStatus[rowIndex] = worstStatus([
        ...fromPhotos,
        ...(rowStatus[rowIndex] === "fail" ? [{ status: "fail" }] : []),
        ...(rowStatus[rowIndex] === "review" ? [{ status: "review" }] : []),
      ]);
    }
  });

  (shown?.findings || []).forEach((finding) => {
    const row = checkedRows[finding.record - 1];
    if (row != null) findings.push({ ...finding, record: row + 1 });
  });

  const commentFindings = comment
    ? cellFindings(shown, comment.row, comment.field)
    : [];

  return (
    <div className="record-entry">
      <div className="record-entry__table-wrap">
        <table className="record-entry__table">
          <thead>
            <tr>
              <th>#</th>
              <th>Check</th>
              {schemaFields.map((field) => (
                <th key={field.field_name}>
                  {field.field_name}
                  {field.is_required && <span className="record-entry__required"> *</span>}
                </th>
              ))}
              <th aria-label="Remove" />
            </tr>
          </thead>

          <tbody>
            {records.map((record, rowIndex) => (
              <tr key={record._key}>
                <td className="record-entry__number">{rowIndex + 1}</td>

                <td>
                  {rowStatus[rowIndex] ? (
                    <StatusBadge status={rowStatus[rowIndex]} />
                  ) : (
                    <span className="record-entry__pending">–</span>
                  )}
                </td>

                {schemaFields.map((field) => {
                  const name = field.field_name;
                  const findingsHere = cellFindings(shown, rowIndex, name);
                  const flagged = findingsHere.length > 0;
                  const severe = findingsHere.some((f) => f.status === "fail");
                  const photo = photos[photoKey(record, name)];
                  const className = [
                    "record-entry__input",
                    flagged && "record-entry__input--flagged",
                    severe && "record-entry__input--fail",
                  ].filter(Boolean).join(" ");

                  const register = (element) => {
                    if (element) inputs.current.set(cellKey(rowIndex, name), element);
                    else inputs.current.delete(cellKey(rowIndex, name));
                  };

                  const showComment = () => {
                    if (flagged) {
                      setComment({
                        row: rowIndex,
                        field: name,
                        anchor: inputs.current.get(cellKey(rowIndex, name)),
                      });
                    }
                  };

                  return (
                    <td key={name} className="record-entry__cell">
                      {isImageField(field) ? (
                        <div
                          ref={register}
                          className={[
                            "record-entry__photo",
                            flagged && "record-entry__photo--flagged",
                            severe && "record-entry__photo--fail",
                          ].filter(Boolean).join(" ")}
                        >
                          {photo && (
                            <button
                              type="button"
                              className="record-entry__photo-preview"
                              onClick={showComment}
                              aria-label={`Photo for record ${rowIndex + 1}: ${photo.file.name}`}
                            >
                              <img src={photo.url} alt="" />
                              {photo.checking && <span className="record-entry__photo-checking">Checking…</span>}
                            </button>
                          )}

                          <label className="record-entry__photo-button">
                            {photo ? "Change" : "Choose photo"}
                            <input
                              type="file"
                              accept="image/*"
                              aria-label={`${name}, record ${rowIndex + 1}`}
                              onChange={(event) => {
                                choosePhoto(rowIndex, name, event.target.files?.[0]);
                                event.target.value = "";
                              }}
                            />
                          </label>
                        </div>
                      ) : field.data_type === "boolean" ? (
                        <select
                          ref={register}
                          className={className}
                          value={record[name]}
                          onChange={(event) =>
                            changeValue(rowIndex, name, event.target.value, { immediate: true })
                          }
                          onFocus={showComment}
                        >
                          <option value="">–</option>
                          <option value="true">Yes</option>
                          <option value="false">No</option>
                        </select>
                      ) : (
                        <input
                          ref={register}
                          type={inputType(field)}
                          className={className}
                          value={record[name]}
                          onChange={(event) => changeValue(rowIndex, name, event.target.value)}
                          onFocus={showComment}
                          onClick={showComment}
                          aria-label={`${name}, record ${rowIndex + 1}`}
                          aria-invalid={flagged || undefined}
                        />
                      )}

                      {flagged && (
                        <span
                          className={severe ? "record-entry__dot record-entry__dot--fail" : "record-entry__dot"}
                          aria-hidden="true"
                        />
                      )}

                      {!flagged && confirmed[confirmKey(record, name)]?.value === record[name] && (
                        <span className="record-entry__confirmed" title="You confirmed this value is correct">
                          ✓
                        </span>
                      )}
                    </td>
                  );
                })}

                <td>
                  <button
                    type="button"
                    className="record-entry__remove"
                    onClick={() => removeRecord(rowIndex)}
                    aria-label={`Remove record ${rowIndex + 1}`}
                  >
                    ×
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="record-entry__actions">
        <button type="button" className="record-entry__secondary" onClick={addRecord}>
          + Add record
        </button>

        <button
          type="button"
          className="record-entry__secondary"
          onClick={() => runCheck()}
          disabled={checking}
        >
          {checking ? "Checking..." : "Check all records"}
        </button>

        <span className="record-entry__live" aria-live="polite">
          {checking ? "AI is checking…" : check ? "Checked as you type" : ""}
        </span>

        <button
          type="button"
          className="record-entry__primary"
          onClick={handleSubmit}
          disabled={submitting}
        >
          {submitting ? "Submitting..." : "Submit records"}
        </button>
      </div>

      {error && <div className="record-entry__error">{error}</div>}

      {check?.note && <p className="record-entry__note">{check.note}</p>}

      {check && findings.length > 0 && (
        <div className="record-entry__results">
          <p className="record-entry__context">
            Checked against {check.reference_rows} rows already collected for this request.
          </p>
          <FindingsList findings={findings} />
        </div>
      )}

      {comment && (
        <FieldComment
          anchor={comment.anchor}
          findings={commentFindings}
          onClose={closeComment}
          onApply={(suggestion) => {
            changeValue(comment.row, comment.field, suggestion, { immediate: true });
            setComment(null);
          }}
          onConfirm={(checks) => {
            const record = records[comment.row];
            setConfirmed((previous) => ({
              ...previous,
              [confirmKey(record, comment.field)]: {
                field: comment.field,
                value: record[comment.field],
                checks,
              },
            }));
            setComment(null);
          }}
        />
      )}
    </div>
  );
}

export default RecordEntry;
