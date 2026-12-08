import { categoryStyle } from "../../constants/categories";

import "./discovery.css";

function CategoryBadge({ name }) {
  const label = name || "Other";

  return (
    <span className="category-badge" style={categoryStyle(label)}>
      {label}
    </span>
  );
}

export default CategoryBadge;
