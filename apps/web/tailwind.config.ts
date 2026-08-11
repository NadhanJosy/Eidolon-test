import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      boxShadow: {
        veil: "var(--shadow-overlay)",
        raised: "var(--shadow-raised)"
      },
      maxWidth: {
        chat: "var(--measure-chat)",
        copy: "var(--measure-copy)"
      },
      transitionDuration: {
        DEFAULT: "var(--motion-fast)",
        base: "var(--motion-base)",
        slow: "var(--motion-slow)"
      },
      transitionTimingFunction: {
        arrive: "var(--ease-arrive)"
      }
    }
  },
  plugins: []
};

export default config;
