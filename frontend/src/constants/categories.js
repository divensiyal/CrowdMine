// The request categories, matching the backend's app/core/categories.py.
// Each has a colour used for its badge and filter chip.
export const CATEGORIES = [
  { name: "Consumer Research", color: "#4f46e5", soft: "#eef2ff" },
  { name: "NLP & Text", color: "#7c3aed", soft: "#f3e8ff" },
  { name: "Computer Vision", color: "#db2777", soft: "#fce7f3" },
  { name: "Healthcare", color: "#dc2626", soft: "#fee2e2" },
  { name: "Finance & Economics", color: "#b45309", soft: "#fef3c7" },
  { name: "Environment & Climate", color: "#15803d", soft: "#dcfce7" },
  { name: "Transport & Geospatial", color: "#0e7490", soft: "#cffafe" },
  { name: "Education", color: "#1d4ed8", soft: "#dbeafe" },
  { name: "Social Science", color: "#9333ea", soft: "#f3e8ff" },
  { name: "Other", color: "#475569", soft: "#f1f5f9" },
];

export const CATEGORY_NAMES = CATEGORIES.map((category) => category.name);

export function categoryStyle(name) {
  const category =
    CATEGORIES.find((item) => item.name === name) ||
    CATEGORIES[CATEGORIES.length - 1];

  return { color: category.color, background: category.soft };
}
