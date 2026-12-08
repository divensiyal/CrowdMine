import { useId } from "react";

// CrowdMine's logo: a faceted gem, since the platform "mines" good data
// from the crowd.
function BrandMark({ size = 28 }) {
  const gradientId = useId();

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#4f46e5" />
          <stop offset="100%" stopColor="#7c3aed" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#${gradientId})`} />
      <path d="M16 6.5 24.5 13 16 25.5 7.5 13Z" fill="#ffffff" fillOpacity="0.95" />
      <path d="M7.5 13h17L16 25.5Z" fill="#c7d2fe" />
      <path d="M12 13 16 6.5 20 13 16 25.5Z" fill="#ffffff" fillOpacity="0.55" />
    </svg>
  );
}

export default BrandMark;
