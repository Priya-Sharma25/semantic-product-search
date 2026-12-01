/** Colors come from CSS variables in src/index.css (mint theme), so every page shares one palette. */
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        bg: v("bg"), surface: v("surface"), sunk: v("sunk"), band: v("band"),
        ink: v("ink"), heading: v("heading"), muted: v("muted"), line: v("line"),
        primary: v("primary"), "primary-soft": v("primary-soft"),
        accent: v("accent"), "accent-hover": v("accent-hover"), "accent-line": v("accent-line"),
        mark: v("mark"), "mark-soft": v("mark-soft"), star: v("star"),
        beauty: v("beauty"), appliances: v("appliances"), games: v("games"),
        "chart-mint": v("chart-mint"), "chart-lavender": v("chart-lavender"), "chart-sky": v("chart-sky"),
      },
      fontFamily: {
        display: ['"Plus Jakarta Sans"', "ui-sans-serif", "system-ui", "sans-serif"],
        sans: ['"Inter"', "ui-sans-serif", "system-ui", "-apple-system", '"Segoe UI"', "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgb(24 80 40 / 0.05), 0 4px 16px rgb(24 80 40 / 0.06)",
      },
    },
  },
  plugins: [],
};
