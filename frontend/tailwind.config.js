/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,ts}'],
  theme: {
    extend: {
      colors: {
        primary: 'var(--c-primary)',
        'primary-hover': 'var(--c-primary-hover)',
        ink: 'var(--c-ink)',
        'ink-2': 'var(--c-ink-2)',
        bg: 'var(--c-bg)',
        card: 'var(--c-card)',
        line: 'var(--c-line)',
      },
    },
  },
  plugins: [],
}