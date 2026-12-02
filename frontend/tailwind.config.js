/*
 * The MIT License (MIT)
 *
 * Copyright (c) 2022-present David G. Simmons
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

/** @type {import('tailwindcss').Config} */
/** Colour backed by an "R G B" CSS variable, with Tailwind opacity support. */
const v = (name) => `rgb(var(${name}) / <alpha-value>)`;
/** Same variable as a plain CSS colour (for plugin config, where <alpha-value> is not substituted). */
const c = (name, alpha) => (alpha === undefined ? `rgb(var(${name}))` : `rgb(var(${name}) / ${alpha})`);

export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          50: '#f0fdfa',
          100: '#ccfbf1',
          200: '#99f6e4',
          300: v('--primary-300'),
          400: v('--primary-400'),
          500: '#14b8a6',
          600: '#0d9488',
          700: '#0f766e',
          800: '#115e59',
          900: '#134e4a',
          950: '#042f2e',
        },
        // Neutral scale. Values come from CSS variables (src/index.css) so the
        // whole UI follows the active theme: in the dark theme 950 is the
        // darkest surface and 50 the lightest text; the light theme inverts it.
        dark: {
          50: v('--dark-50'),
          100: v('--dark-100'),
          200: v('--dark-200'),
          300: v('--dark-300'),
          400: v('--dark-400'),
          500: v('--dark-500'),
          600: v('--dark-600'),
          700: v('--dark-700'),
          800: v('--dark-800'),
          900: v('--dark-900'),
          950: v('--dark-950'),
        },
        // Fixed colours that must not follow the theme.
        ink: '#020617', // text on primary-coloured surfaces
        // Boundary of form controls: at least 3:1 against every surface (WCAG 1.4.11).
        control: v('--control'),
        // Accent shades used for text: light on dark surfaces, dark on light ones.
        red: { 400: v('--red-400') },
        yellow: { 400: v('--yellow-400') },
        green: { 400: v('--green-400'), 500: v('--green-500') },
        blue: { 300: v('--blue-300'), 400: v('--blue-400') },
        orange: { 400: v('--orange-400') },
      },
      fontFamily: {
        sans: ['DM Sans', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Menlo', 'Monaco', 'monospace'],
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'spin-slow': 'spin 2s linear infinite',
        'bounce-subtle': 'bounce 2s ease-in-out infinite',
      },
      boxShadow: {
        'glow': '0 0 20px rgba(20, 184, 166, 0.3)',
        'glow-lg': '0 0 40px rgba(20, 184, 166, 0.4)',
      },
      typography: ({ theme }) => ({
        invert: {
          css: {
            '--tw-prose-body': c('--dark-300'),
            '--tw-prose-headings': c('--dark-100'),
            '--tw-prose-lead': c('--dark-300'),
            '--tw-prose-links': c('--primary-400'),
            '--tw-prose-bold': c('--dark-200'),
            '--tw-prose-counters': theme('colors.primary[500]'),
            '--tw-prose-bullets': theme('colors.primary[500]'),
            '--tw-prose-hr': c('--dark-700'),
            '--tw-prose-quotes': c('--dark-400'),
            '--tw-prose-quote-borders': theme('colors.primary[500]'),
            '--tw-prose-captions': c('--dark-400'),
            '--tw-prose-code': c('--primary-300'),
            '--tw-prose-pre-code': c('--dark-300'),
            '--tw-prose-pre-bg': c('--dark-950'),
            '--tw-prose-th-borders': c('--dark-600'),
            '--tw-prose-td-borders': c('--dark-700'),
            // Custom overrides
            'h1': {
              borderBottom: `2px solid ${theme('colors.primary[500]')}`,
              paddingBottom: '0.75rem',
              marginBottom: '1.5rem',
            },
            'h2': {
              borderBottom: `1px solid ${c('--dark-700')}`,
              paddingBottom: '0.5rem',
              marginTop: '2.5rem',
            },
            'a': {
              textDecoration: 'underline',
              textUnderlineOffset: '0.15em',
              textDecorationThickness: '1px',
              '&:hover': {
                textDecorationThickness: '2px',
              },
            },
            'code': {
              backgroundColor: c('--dark-800'),
              padding: '0.125rem 0.375rem',
              borderRadius: '0.25rem',
              fontWeight: '400',
            },
            'code::before': { content: '""' },
            'code::after': { content: '""' },
            'pre': {
              border: `1px solid ${c('--dark-700')}`,
              borderRadius: '0.5rem',
            },
            'pre code': {
              backgroundColor: 'transparent',
              padding: '0',
            },
            'blockquote': {
              backgroundColor: c('--dark-800', 0.5),
              borderRadius: '0 0.5rem 0.5rem 0',
              padding: '0.5rem 1rem',
              fontStyle: 'normal',
            },
            'thead': {
              backgroundColor: c('--dark-800'),
            },
            'th': {
              padding: '0.75rem 1rem',
            },
            'td': {
              padding: '0.75rem 1rem',
            },
            'tbody tr:nth-child(even)': {
              backgroundColor: c('--dark-800', 0.5),
            },
          },
        },
      }),
    },
  },
  plugins: [
    require('@tailwindcss/typography'),
  ],
}
