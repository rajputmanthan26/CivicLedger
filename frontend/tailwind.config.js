/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "Noto Sans Devanagari", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        civic: {
          navy: "#173B60",
          navyDark: "#102D4A",
          saffron: "#E98B32",
          green: "#13834B",
          bg: "#F4F6F8",
          ink: "#263445",
        },
      },
    },
  },
  plugins: [],
};
