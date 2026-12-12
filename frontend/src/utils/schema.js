// Helpers for working with a request's schema fields on the client.

const TYPE_ALIASES = {
  string: "text",
  str: "text",
  float: "number",
  decimal: "number",
  numeric: "number",
  int: "integer",
  bool: "boolean",
  timestamp: "datetime",
};

export function canonicalType(dataType) {
  const type = (dataType || "text").toLowerCase();

  return TYPE_ALIASES[type] || type;
}

function formatNumber(value) {
  return Number.isInteger(value) ? String(value) : String(value);
}

// Human-readable summary of a field's rules, e.g. "0 – 120" or "one of: A, B".
export function describeConstraints(field) {
  const parts = [];
  const type = canonicalType(field.data_type);
  const hasMin = field.min_value !== null && field.min_value !== undefined;
  const hasMax = field.max_value !== null && field.max_value !== undefined;

  if (hasMin || hasMax) {
    const unit = type === "text" ? " characters" : "";

    if (hasMin && hasMax) {
      parts.push(
        `${formatNumber(field.min_value)}–${formatNumber(field.max_value)}${unit}`
      );
    } else if (hasMin) {
      parts.push(`at least ${formatNumber(field.min_value)}${unit}`);
    } else {
      parts.push(`at most ${formatNumber(field.max_value)}${unit}`);
    }
  }

  if (field.allowed_values?.length) {
    parts.push(`one of: ${field.allowed_values.join(", ")}`);
  }

  return parts.join(" · ");
}

function csvEscape(value) {
  const text = String(value ?? "");

  return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

// Build a CSV template (header row + one example row) for contributors.
export function buildCsvTemplate(fields) {
  const header = fields.map((field) => csvEscape(field.field_name));

  const example = fields.map((field) => {
    if (field.allowed_values?.length) {
      return csvEscape(field.allowed_values[0]);
    }

    switch (canonicalType(field.data_type)) {
      case "number":
        return field.min_value ?? 1.5;
      case "integer":
        return field.min_value ?? 1;
      case "boolean":
        return "true";
      case "date":
        return "2026-01-31";
      case "datetime":
        return "2026-01-31 14:30";
      case "url":
        return "https://example.com";
      case "email":
        return "name@example.com";
      default:
        return "example";
    }
  });

  return `${header.join(",")}\n${example.join(",")}\n`;
}

export function downloadTextFile(content, filename, type = "text/csv") {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");

  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();

  URL.revokeObjectURL(url);
}

export function inputTypeFor(field) {
  switch (canonicalType(field.data_type)) {
    case "number":
    case "integer":
      return "number";
    case "date":
      return "date";
    case "datetime":
      return "datetime-local";
    case "url":
      return "url";
    case "email":
      return "email";
    default:
      return "text";
  }
}
