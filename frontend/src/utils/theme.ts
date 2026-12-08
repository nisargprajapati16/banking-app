export type Theme = "light" | "dark";

export const THEME_STORAGE_KEY = "banking_theme";

export function isValidTheme(value: unknown): value is Theme {
  return value === "light" || value === "dark";
}

export function readStoredTheme(): Theme | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    return isValidTheme(raw) ? raw : null;
  } catch {
    return null;
  }
}

export function writeStoredTheme(theme: Theme): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // Gracefully absorb SecurityError, QuotaExceededError, or unavailable storage
  }
}

export function getSystemPreferredTheme(): Theme {
  if (typeof window === "undefined") {
    return "light";
  }
  try {
    const prefersDark = Boolean(
      window.matchMedia?.("(prefers-color-scheme: dark)")?.matches,
    );
    return prefersDark ? "dark" : "light";
  } catch {
    return "light";
  }
}

export function resolveInitialTheme(): Theme {
  return readStoredTheme() ?? getSystemPreferredTheme();
}

export function applyThemeToDocument(theme: Theme): void {
  if (typeof document === "undefined") {
    return;
  }
  const root = document.documentElement;
  root.classList.toggle("dark", theme === "dark");
  root.dataset.theme = theme;
  root.style.colorScheme = theme;
}
