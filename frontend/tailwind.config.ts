import type { Config } from "tailwindcss";

// FreshStart palette: a placement-season mail desk. Paper and ink, inland-letter
// blue for actions, and rubber-stamp colours for what happened to each letter.
// Every text/background pairing used here meets WCAG AA (4.5:1) or better.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F6F8FB",
        surface: "#FFFFFF",
        ink: "#14213D",
        muted: "#4A5672",
        line: "#D9E0EC",
        inland: { DEFAULT: "#2449A8", deep: "#1B3784", wash: "#E9EFFB" },
        stamp: { DEFAULT: "#B42318", wash: "#FDECEA" },
        rescue: { DEFAULT: "#17663F", wash: "#E7F4EC" },
        caution: { DEFAULT: "#8A5A00", wash: "#FFF4D6" },
      },
      fontFamily: {
        display: ["var(--font-display)", "system-ui", "sans-serif"],
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      keyframes: {
        // One deliberate motion: a stamp landing when a verdict arrives.
        thunk: {
          "0%": { transform: "scale(1.35) rotate(-6deg)", opacity: "0" },
          "60%": { transform: "scale(0.96) rotate(-2deg)", opacity: "1" },
          "100%": { transform: "scale(1) rotate(-2deg)", opacity: "1" },
        },
      },
      animation: { thunk: "thunk 260ms cubic-bezier(.2,.8,.3,1) both" },
    },
  },
  plugins: [],
};

export default config;
