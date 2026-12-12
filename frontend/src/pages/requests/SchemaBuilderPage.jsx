import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { getRequest } from "../../services/api/requests";
import {
  addSchemaField,
  deleteSchemaField,
} from "../../services/api/schema";

import LoadingSpinner from "../../components/common/LoadingSpinner";
import ErrorState from "../../components/common/ErrorState";
import { describeConstraints } from "../../utils/schema";

import "../../components/data/DataComponents.css";
import "./SchemaBuilderPage.css";

const DATA_TYPES = [
  { value: "text", label: "Text" },
  { value: "number", label: "Number (decimal)" },
  { value: "integer", label: "Whole number" },
  { value: "boolean", label: "Yes / No" },
  { value: "date", label: "Date" },
  { value: "datetime", label: "Date & time" },
  { value: "email", label: "Email" },
  { value: "url", label: "URL" },
];

const RANGE_TYPES = ["number", "integer", "text"];
const OPTION_TYPES = ["text", "number", "integer"];

function blankField(id) {
  return {
    id,
    field_name: "",
    data_type: "text",
    is_required: true,
    description: "",
    min_value: "",
    max_value: "",
    allowed_values: "",
    showRules: false,
  };
}

function toPayload(field) {
  const payload = {
    field_name: field.field_name.trim(),
    data_type: field.data_type,
    is_required: field.is_required,
  };

  if (field.description.trim()) {
    payload.description = field.description.trim();
  }

  if (RANGE_TYPES.includes(field.data_type)) {
    if (field.min_value !== "") payload.min_value = Number(field.min_value);
    if (field.max_value !== "") payload.max_value = Number(field.max_value);
  }

  if (OPTION_TYPES.includes(field.data_type) && field.allowed_values.trim()) {
    payload.allowed_values = field.allowed_values
      .split(",")
      .map((value) => value.trim())
      .filter(Boolean);
  }

  return payload;
}

function SchemaBuilderPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const requestId = searchParams.get("requestId");
  const nextId = useRef(1);

  const [request, setRequest] = useState(null);
  const [existingFields, setExistingFields] = useState([]);
  const [fields, setFields] = useState([]);

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    async function load() {
      if (!requestId) {
        setLoadError("Request ID is missing.");
        setLoading(false);
        return;
      }

      try {
        const data = await getRequest(requestId);

        setRequest(data);
        setExistingFields(data.schema || []);

        if (!data.schema?.length) {
          setFields([blankField(nextId.current++)]);
        }
      } catch (error) {
        setLoadError(error.message || "Unable to load the request.");
      } finally {
        setLoading(false);
      }
    }

    load();
  }, [requestId]);

  function addField() {
    setFields((previous) => [...previous, blankField(nextId.current++)]);
  }

  function removeField(id) {
    setFields((previous) => previous.filter((field) => field.id !== id));
  }

  function updateField(id, key, value) {
    setFields((previous) =>
      previous.map((field) =>
        field.id === id ? { ...field, [key]: value } : field
      )
    );
    setError("");
  }

  async function handleDeleteExisting(fieldId) {
    try {
      setError("");
      await deleteSchemaField(requestId, fieldId);
      setExistingFields((previous) =>
        previous.filter((field) => field.id !== fieldId)
      );
    } catch (error) {
      setError(error.message || "Unable to delete the field.");
    }
  }

  function validate() {
    const names = existingFields.map((field) =>
      field.field_name.trim().toLowerCase()
    );

    for (const field of fields) {
      const name = field.field_name.trim();

      if (!name) {
        return "Please enter a name for every field.";
      }

      if (names.includes(name.toLowerCase())) {
        return `The field name "${name}" is used more than once.`;
      }

      names.push(name.toLowerCase());

      if (
        field.min_value !== "" &&
        field.max_value !== "" &&
        Number(field.min_value) > Number(field.max_value)
      ) {
        return `"${name}": minimum cannot be greater than maximum.`;
      }
    }

    if (existingFields.length === 0 && fields.length === 0) {
      return "Add at least one field.";
    }

    return "";
  }

  async function handleSubmit(event) {
    event.preventDefault();

    const validationError = validate();

    if (validationError) {
      setError(validationError);
      return;
    }

    setIsSaving(true);
    setError("");

    try {
      for (const field of fields) {
        const saved = await addSchemaField(requestId, toPayload(field));

        // Keep track of saved fields so a retry doesn't add them twice.
        setExistingFields((previous) => [
          ...previous,
          { ...saved, id: saved.field_id },
        ]);
        setFields((previous) =>
          previous.filter((item) => item.id !== field.id)
        );
      }

      navigate(`/requests/${requestId}`);
    } catch (error) {
      console.error("Schema creation failed:", error);
      setError(error.message || "Unable to save the schema.");
    } finally {
      setIsSaving(false);
    }
  }

  if (loading) {
    return <LoadingSpinner />;
  }

  if (loadError) {
    return <ErrorState message={loadError} />;
  }

  const editable = request?.is_owner && request?.status === "draft";

  if (!editable) {
    return (
      <ErrorState message="The schema can only be changed while the request is a draft." />
    );
  }

  return (
    <div className="schema-page">
      <div className="schema-header">
        <div>
          <Link to={`/requests/${requestId}`} className="schema-back">
            ← Back to Request
          </Link>

          <p className="schema-eyebrow">Request Setup</p>

          <h1>Define Your Data Schema</h1>

          <p className="schema-description">
            Define the fields contributors will provide. Every upload and
            form entry is checked against these rules.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit}>
        {existingFields.length > 0 && (
          <div className="schema-section">
            <div className="schema-section-header">
              <div>
                <h2>Current Fields</h2>
                <p>Already saved for “{request.title}”.</p>
              </div>
            </div>

            <div className="schema-existing-list">
              {existingFields.map((field) => (
                <div className="schema-existing-item" key={field.id}>
                  <div>
                    <strong>{field.field_name}</strong>
                    <span className="cm-muted">
                      {" "}
                      · {field.data_type}
                      {field.is_required ? " · required" : " · optional"}
                      {describeConstraints(field)
                        ? ` · ${describeConstraints(field)}`
                        : ""}
                    </span>
                  </div>

                  <button
                    type="button"
                    className="schema-remove-button"
                    onClick={() => handleDeleteExisting(field.id)}
                  >
                    Delete
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="schema-section">
          <div className="schema-section-header">
            <div>
              <h2>{existingFields.length > 0 ? "New Fields" : "Data Fields"}</h2>
              <p>Add the fields required for each contribution.</p>
            </div>

            <button
              type="button"
              className="schema-add-button"
              onClick={addField}
            >
              + Add Field
            </button>
          </div>

          <div className="schema-fields">
            {fields.length === 0 && (
              <p className="cm-muted">No new fields.</p>
            )}

            {fields.map((field, index) => (
              <div className="schema-field" key={field.id}>
                <div className="schema-field-number">
                  {existingFields.length + index + 1}
                </div>

                <div className="schema-field-content">
                  <div className="schema-field-grid">
                    <div className="form-group">
                      <label htmlFor={`name-${field.id}`}>Field Name</label>
                      <input
                        id={`name-${field.id}`}
                        type="text"
                        placeholder="e.g. city"
                        value={field.field_name}
                        onChange={(event) =>
                          updateField(field.id, "field_name", event.target.value)
                        }
                      />
                    </div>

                    <div className="form-group">
                      <label htmlFor={`type-${field.id}`}>Data Type</label>
                      <select
                        id={`type-${field.id}`}
                        value={field.data_type}
                        onChange={(event) =>
                          updateField(field.id, "data_type", event.target.value)
                        }
                      >
                        {DATA_TYPES.map((type) => (
                          <option key={type.value} value={type.value}>
                            {type.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {field.showRules && (
                    <div className="schema-rules">
                      <div className="form-group">
                        <label htmlFor={`desc-${field.id}`}>
                          Description / instructions
                        </label>
                        <input
                          id={`desc-${field.id}`}
                          type="text"
                          placeholder="Shown to contributors"
                          value={field.description}
                          onChange={(event) =>
                            updateField(field.id, "description", event.target.value)
                          }
                        />
                      </div>

                      {RANGE_TYPES.includes(field.data_type) && (
                        <div className="schema-field-grid">
                          <div className="form-group">
                            <label htmlFor={`min-${field.id}`}>
                              {field.data_type === "text"
                                ? "Min length"
                                : "Minimum"}
                            </label>
                            <input
                              id={`min-${field.id}`}
                              type="number"
                              step="any"
                              value={field.min_value}
                              onChange={(event) =>
                                updateField(field.id, "min_value", event.target.value)
                              }
                            />
                          </div>

                          <div className="form-group">
                            <label htmlFor={`max-${field.id}`}>
                              {field.data_type === "text"
                                ? "Max length"
                                : "Maximum"}
                            </label>
                            <input
                              id={`max-${field.id}`}
                              type="number"
                              step="any"
                              value={field.max_value}
                              onChange={(event) =>
                                updateField(field.id, "max_value", event.target.value)
                              }
                            />
                          </div>
                        </div>
                      )}

                      {OPTION_TYPES.includes(field.data_type) && (
                        <div className="form-group">
                          <label htmlFor={`allowed-${field.id}`}>
                            Allowed values (comma-separated)
                          </label>
                          <input
                            id={`allowed-${field.id}`}
                            type="text"
                            placeholder="e.g. Bangalore, Mumbai, Delhi"
                            value={field.allowed_values}
                            onChange={(event) =>
                              updateField(field.id, "allowed_values", event.target.value)
                            }
                          />
                        </div>
                      )}
                    </div>
                  )}

                  <div className="schema-field-footer">
                    <label className="required-toggle">
                      <input
                        type="checkbox"
                        checked={field.is_required}
                        onChange={(event) =>
                          updateField(field.id, "is_required", event.target.checked)
                        }
                      />
                      Required field
                    </label>

                    <div className="schema-field-footer-actions">
                      <button
                        type="button"
                        className="schema-rules-toggle"
                        onClick={() =>
                          updateField(field.id, "showRules", !field.showRules)
                        }
                      >
                        {field.showRules ? "Hide rules" : "Add rules"}
                      </button>

                      {(fields.length > 1 || existingFields.length > 0) && (
                        <button
                          type="button"
                          className="schema-remove-button"
                          onClick={() => removeField(field.id)}
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {error && <p className="create-request-error">{error}</p>}

        <div className="schema-actions">
          <Link to={`/requests/${requestId}`} className="schema-cancel-button">
            Cancel
          </Link>

          <button
            type="submit"
            className="schema-submit-button"
            disabled={isSaving}
          >
            {isSaving
              ? "Saving Schema..."
              : fields.length > 0
                ? "Save Schema"
                : "Done"}
          </button>
        </div>
      </form>
    </div>
  );
}

export default SchemaBuilderPage;
