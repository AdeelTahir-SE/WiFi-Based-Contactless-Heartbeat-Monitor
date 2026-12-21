// Small stroke icons (no icon library needed).
const PATHS = {
  heart: <path d="M12 20.5s-7.2-4.4-9.2-8.9C1.4 8.4 3.4 4.8 6.9 4.8c2 0 3.4 1.1 5.1 3 1.7-1.9 3.1-3 5.1-3 3.5 0 5.5 3.6 4.1 6.8-2 4.5-9.2 8.9-9.2 8.9z" fill="currentColor" stroke="none" />,
  pulse: <path d="M2 12h4l2.5-6 4 12 3-8 1.5 2H22" />,
  wifi: <><path d="M2 8.5a15 15 0 0 1 20 0" /><path d="M5 12a10.5 10.5 0 0 1 14 0" /><path d="M8.5 15.5a5 5 0 0 1 7 0" /><circle cx="12" cy="19" r="1.2" fill="currentColor" /></>,
  wave: <path d="M2 12c2-5 4-5 6 0s4 5 6 0 4-5 6 0 2 3 2 3" />,
  book: <><path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H20v16H5.5A1.5 1.5 0 0 0 4 20.5z" /><path d="M4 20.5A1.5 1.5 0 0 0 5.5 22H20" /></>,
  lungs: <path d="M12 3v8m0 0c-1 2-3 3-5 3M12 11c1 2 3 3 5 3M7 6C4 7 3 11 3 15c0 3 2 4 4 3l3-2V9M17 6c3 1 4 5 4 9 0 3-2 4-4 3l-3-2V9" />,
  gauge: <><path d="M4 18a9 9 0 1 1 16 0" /><path d="M12 13l4-4" /><circle cx="12" cy="13" r="1.3" fill="currentColor" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  bell: <><path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z" /><path d="M10 21h4" /></>,
  chip: <><rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /></>,
  sun: <><circle cx="12" cy="12" r="4.2" /><path d="M12 2.5v2.2M12 19.3v2.2M21.5 12h-2.2M4.7 12H2.5M18.7 5.3l-1.6 1.6M6.9 17.1l-1.6 1.6M18.7 18.7l-1.6-1.6M6.9 6.9 5.3 5.3" /></>,
  moon: <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5a8.5 8.5 0 1 0 10.7 10.7z" fill="currentColor" stroke="none" />,
  spo2: <><path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z" /></>,
};

export function Icon({ name, size = 16, color = "currentColor", className, style }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round"
      strokeLinejoin="round" className={className} style={{ color, flex: "none", ...style }} aria-hidden="true">
      {PATHS[name]}
    </svg>
  );
}
