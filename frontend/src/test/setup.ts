import '@testing-library/jest-dom/vitest'

// Tests read German copy; the app itself follows the browser language.
window.localStorage.setItem('finalarr.language', 'de')

// jsdom has no scrolling; pages call scrollTo when they open.
window.scrollTo = () => undefined
