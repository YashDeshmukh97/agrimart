/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        forest: {
          DEFAULT: '#174D35',
          50: '#ECF5F0',
          100: '#D2E7DC',
          200: '#A5CFBA',
          300: '#72B394',
          400: '#459671',
          500: '#277754',
          600: '#1D5E41',
          700: '#174D35',
          800: '#123D2A',
          900: '#0C2B1D',
        },
        leaf: {
          DEFAULT: '#4F9D69',
          50: '#EEF7F1',
          100: '#D7ECDF',
          200: '#AFD9BF',
          300: '#82C39B',
          400: '#4F9D69',
          500: '#3D8456',
          600: '#2F6A44',
          700: '#265437',
        },
        offwhite: {
          DEFAULT: '#F8F9F4',
          50: '#FFFFFF',
          100: '#F8F9F4',
          200: '#EFF2E7',
          300: '#E2E7D5',
        },
        gold: {
          DEFAULT: '#E5B94B',
          50: '#FDF8EA',
          100: '#FAF0CE',
          200: '#F4DF9B',
          300: '#EDC968',
          400: '#E5B94B',
          500: '#D29E24',
          600: '#AD7D18',
          700: '#865F14',
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', '"Inter"', '"Noto Sans Devanagari"', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        card: '0 1px 3px 0 rgba(23, 77, 53, 0.06), 0 1px 2px -1px rgba(23, 77, 53, 0.04)',
        elevated: '0 10px 25px -5px rgba(23, 77, 53, 0.10), 0 4px 10px -4px rgba(23, 77, 53, 0.06)',
      },
    },
  },
  plugins: [],
};
