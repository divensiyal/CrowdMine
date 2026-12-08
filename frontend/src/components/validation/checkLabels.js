// Short titles for each kind of finding, used as the heading of a pop-up
// comment. The finding's own message gives the details.
const CHECK_LABELS = {
  // Schema rules
  required: "Required value missing",
  type: "Wrong type of value",
  min_value: "Below the minimum",
  max_value: "Above the maximum",
  allowed_values: "Not an allowed value",
  column_present: "Column missing",
  unknown_field: "Unknown field",

  // Numbers
  numeric_anomaly: "Unusual value",
  relationship_anomaly: "Doesn't fit related values",

  // Categories
  category_typo: "Possible typo",
  category_combination: "Unusual combination",
  category_group_deviation: "Unusual for this group",

  // Dates
  date_outlier: "Unusual date",
  future_date: "Date in the future",
  date_order: "Dates out of order",

  // Text
  text_junk: "Looks like junk text",
  text_off_topic: "Looks off-topic",
  text_near_duplicate: "Possible copy",
  text_length: "Unusual length",
  broken_encoding: "Broken characters",

  // Formats
  format: "Unexpected format",
  duplicate_identifier: "Duplicate ID",

  // Built-in knowledge (works from the first record)
  text_unlikely_english: "Doesn't read like English",
  text_other_script: "Different script",
  implausible_value: "Unrealistic value",
  implausible_date: "Unrealistic date",
  invalid_email: "Invalid email address",
  invalid_url: "Invalid web address",
  invalid_phone: "Invalid phone number",

  // Images
  image_missing: "Image missing",
  image_unreadable: "Not a readable image",
  image_too_small: "Image too small",
  image_small_for_set: "Smaller than the others",
  image_blurry: "Looks blurry",
  image_too_dark: "Too dark",
  image_too_bright: "Too bright",
  image_blank: "Blank image",
  image_near_duplicate: "Possible duplicate",
  image_unusual_content: "Unlike the other images",
  image_wrong_subject: "Not what the request asks for",
};

// Statistical findings: the value is rare compared with the data so far,
// which does not make it wrong (a very high income can be real). The
// contributor can confirm these; likely mistakes (typos, junk text,
// impossible values, broken rules) are not in this list.
export const UNUSUAL_CHECKS = new Set([
  "numeric_anomaly",
  "relationship_anomaly",
  "category_group_deviation",
  "category_combination",
  "date_outlier",
  "future_date",
  "text_length",
  "text_off_topic",
  "image_unusual_content",
  "image_small_for_set",
]);

export function isUnusualOnly(findings) {
  return findings.length > 0 && findings.every(
    (finding) => finding.status === "review" && UNUSUAL_CHECKS.has(finding.check)
  );
}

export function checkLabel(check) {
  return CHECK_LABELS[check] || "Possible problem";
}

export default CHECK_LABELS;
