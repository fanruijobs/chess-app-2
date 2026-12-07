export const LEGACY_BASE = (
  import.meta.env.VITE_LEGACY_URL ??
  `${window.location.protocol}//${window.location.hostname}:8000`
).replace(/\/$/, "");
