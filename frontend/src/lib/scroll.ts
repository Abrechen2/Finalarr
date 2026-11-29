import { useEffect } from 'react'

// Where the series list was scrolled to, so "back" from a series returns there. Session
// storage can be missing or throw; then the list simply opens at the top.
const KEY = 'finalarr.listScroll'

/** Remember the scroll position of the list shown at ``listUrl``. */
export function rememberScroll(listUrl: string): void {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify({ listUrl, y: window.scrollY }))
  } catch {
    // Not remembered.
  }
}

/** Once the list at ``listUrl`` has rendered its rows, scroll back to where it was. */
export function useRestoreScroll(listUrl: string, ready: boolean): void {
  useEffect(() => {
    if (!ready) return
    try {
      const saved = JSON.parse(window.sessionStorage.getItem(KEY) ?? 'null') as {
        listUrl: string
        y: number
      } | null
      if (saved?.listUrl !== listUrl) return
      window.sessionStorage.removeItem(KEY)
      window.scrollTo(0, saved.y)
    } catch {
      // Nothing to restore.
    }
  }, [listUrl, ready])
}

/** Start a page at the top (the router keeps the previous page's position). */
export function useScrollToTop(key: string): void {
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [key])
}
