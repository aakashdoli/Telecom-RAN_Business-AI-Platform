/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        canvas: '#050811',
        surface: '#0B1120',
        panel: '#0E1629',
        border: '#1A2744',
        accent: '#0EA5E9',
      },
    },
  },
  plugins: [],
}
