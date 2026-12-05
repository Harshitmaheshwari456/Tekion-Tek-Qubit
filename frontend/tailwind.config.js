/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'] },
      colors: {
        brand: { 50: '#eef4ff', 100: '#d9e5ff', 500: '#2f5bea', 600: '#2448c9', 700: '#1c389e', 900: '#0f1f52' },
        ink: { 900: '#0b1220', 700: '#2a3550', 500: '#5a6784', 300: '#aab4c8', 100: '#e8ecf4', 50: '#f5f7fb' },
      },
      boxShadow: { card: '0 1px 2px rgba(16,24,40,.06), 0 8px 24px -12px rgba(16,24,40,.18)' },
      keyframes: {
        pulseRing: { '0%': { transform: 'scale(.9)', opacity: '.8' }, '100%': { transform: 'scale(1.8)', opacity: '0' } },
        slideIn: { from: { transform: 'translateY(8px)', opacity: '0' }, to: { transform: 'translateY(0)', opacity: '1' } },
      },
      animation: { pulseRing: 'pulseRing 1.6s cubic-bezier(.2,.8,.2,1) infinite', slideIn: 'slideIn .35s ease-out' },
    },
  },
  plugins: [],
}
