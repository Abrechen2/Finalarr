import { useState } from 'react'

export function preference<T>(key: string, fallback: T): T {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem('finalarr.' + key) ?? 'null')
    if (Array.isArray(fallback))
      return Array.isArray(saved) && saved.every((v) => Number.isInteger(v))
        ? (saved as T)
        : fallback
    return saved !== null && typeof saved === typeof fallback ? (saved as T) : fallback
  } catch {
    return fallback
  }
}

export function usePreference<T>(key: string, fallback: T) {
  const [value, setValue] = useState<T>(() => preference(key, fallback))
  return [
    value,
    (next: T) => {
      setValue(next)
      try {
        localStorage.setItem('finalarr.' + key, JSON.stringify(next))
      } catch {
        /* Session only */
      }
    },
  ] as const
}
