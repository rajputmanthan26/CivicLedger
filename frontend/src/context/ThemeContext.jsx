import React, { createContext, useContext, useEffect, useState } from "react";

const ThemeContext = createContext(null);

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(() => {
    const saved = localStorage.getItem("civicledger_theme");
    return saved === "dark" ? "dark" : "light";
  });

  const [fontScale, setFontScale] = useState(() => {
    return localStorage.getItem("civicledger_font_scale") || "normal";
  });

  const [highContrast, setHighContrast] = useState(() => {
    return localStorage.getItem("civicledger_contrast") === "true";
  });

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") root.classList.add("dark");
    else root.classList.remove("dark");
    localStorage.setItem("civicledger_theme", theme);
  }, [theme]);

  useEffect(() => {
    const root = document.documentElement;
    const sizeMap = { small: "14px", normal: "16px", large: "18px" };
    root.style.fontSize = sizeMap[fontScale] || "16px";
    localStorage.setItem("civicledger_font_scale", fontScale);
  }, [fontScale]);

  useEffect(() => {
    const root = document.documentElement;
    if (highContrast) root.classList.add("high-contrast");
    else root.classList.remove("high-contrast");
    localStorage.setItem("civicledger_contrast", String(highContrast));
  }, [highContrast]);

  const toggleTheme = () => setTheme((prev) => (prev === "dark" ? "light" : "dark"));

  return (
    <ThemeContext.Provider
      value={{
        theme,
        setTheme,
        toggleTheme,
        fontScale,
        setFontScale,
        highContrast,
        setHighContrast,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}
