/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: "#071A35",
        "navy-900": "#04101F",
        royal: "#1677FF",
        "royal-dark": "#0F5FCC",
        lightblue: "#EAF3FF",
        bggray: "#F5F7FA",
        darktext: "#172033",
        mutedtext: "#667085",
        line: "#DCE3EC"
      },
      fontFamily: {
        heading: ["Poppins", "sans-serif"],
        body: ["Inter", "sans-serif"]
      },
      maxWidth: {
        campus: "1440px"
      },
      boxShadow: {
        university: "0 12px 32px rgba(7, 26, 53, 0.08)"
      }
    }
  },
  plugins: []
};
