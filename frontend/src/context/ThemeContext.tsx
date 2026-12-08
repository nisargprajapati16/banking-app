import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  applyThemeToDocument,
  readStoredTheme,
  resolveInitialTheme,
  writeStoredTheme,
  type Theme,
} from "../utils/theme";

export interface ThemeContextValue {
  theme: Theme;
  setTheme: (next: Theme) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(() => resolveInitialTheme());
  const themeRef = useRef<Theme>(theme);
  themeRef.current = theme;
  const hasExplicitSelectionRef = useRef<boolean>(readStoredTheme() !== null);

  useEffect(() => {
    applyThemeToDocument(theme);
  }, [theme]);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }

    let mediaQuery: MediaQueryList;
    try {
      mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    } catch {
      return;
    }

    const handleSystemChange = (event: MediaQueryListEvent) => {
      if (hasExplicitSelectionRef.current || readStoredTheme() !== null) {
        return;
      }
      const next: Theme = event.matches ? "dark" : "light";
      themeRef.current = next;
      applyThemeToDocument(next);
      setThemeState(next);
    };

    if (typeof mediaQuery.addEventListener === "function") {
      mediaQuery.addEventListener("change", handleSystemChange);
      return () => {
        mediaQuery.removeEventListener("change", handleSystemChange);
      };
    }

    return undefined;
  }, []);

  const setTheme = useCallback((next: Theme) => {
    hasExplicitSelectionRef.current = true;
    themeRef.current = next;
    applyThemeToDocument(next);
    writeStoredTheme(next);
    setThemeState(next);
  }, []);

  const toggleTheme = useCallback(() => {
    const next: Theme = themeRef.current === "dark" ? "light" : "dark";
    setTheme(next);
  }, [setTheme]);

  const value = useMemo<ThemeContextValue>(
    () => ({
      theme,
      setTheme,
      toggleTheme,
    }),
    [theme, setTheme, toggleTheme],
  );

  return (
    <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useTheme must be used within a ThemeProvider");
  }
  return ctx;
}
