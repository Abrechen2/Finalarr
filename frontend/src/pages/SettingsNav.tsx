import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import { ArrowRight, Search, X } from 'lucide-react'

import { groups, labels, tabs, type SettingsTab } from './settingsSections'
function normalize(text: string) {
  return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
}

export function SettingsNav({ active }: { active: SettingsTab }) {
  const { t } = useTranslation()
  const [, setParams] = useSearchParams()
  const dialog = useRef<HTMLDialogElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const [query, setQuery] = useState('')
  const words = normalize(query.trim()).split(/\s+/)
  const results = tabs.filter((tab) => {
    const text = normalize(
      [t(labels[tab]), t('settingsNav.hints.' + tab), t('settingsNav.keywords.' + tab)].join(' '),
    )
    return words.every((word) => text.includes(word))
  })
  function open() {
    dialog.current?.showModal()
    field.current?.focus()
  }
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        open()
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [])
  function choose(tab: string) {
    dialog.current?.close()
    setParams({ tab })
  }
  return (
    <>
      <nav
        aria-label={t('settingsNav.sections')}
        className="flex min-w-0 items-center gap-2 min-[1050px]:sticky min-[1050px]:top-6 min-[1050px]:block min-[1050px]:max-h-[calc(100dvh-3rem)] min-[1050px]:overflow-y-auto min-[1050px]:pr-5"
      >
        <select
          className="min-w-0 flex-1 truncate rounded-control border border-line bg-surface p-3 text-sm min-[1050px]:hidden"
          aria-label={t('settings.title')}
          value={active}
          onChange={(e) => choose(e.target.value)}
        >
          {groups.map(([group, items]) => (
            <optgroup key={group} label={t('settingsNav.' + group)}>
              {items.map((tab) => (
                <option key={tab} value={tab}>
                  {t(labels[tab])}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
        <button
          onClick={open}
          aria-haspopup="dialog"
          aria-keyshortcuts="Control+k Meta+k"
          aria-label={t('settingsNav.search')}
          className="flex items-center gap-2 rounded-control border border-line bg-surface p-3 text-sm text-muted hover:border-accent min-[1050px]:mb-6 min-[1050px]:w-full min-[1050px]:px-3 min-[1050px]:py-2"
        >
          <Search size={16} aria-hidden="true" />
          <span className="hidden min-[1050px]:inline">{t('settingsNav.find')}</span>
          <kbd className="ml-auto hidden rounded border border-line bg-bg px-1.5 py-0.5 font-mono text-[10px] min-[1050px]:inline">
            {t('settingsNav.shortcut')}
          </kbd>
        </button>
        <div className="hidden space-y-5 min-[1050px]:block">
          {groups.map(([group, items]) => (
            <div key={group}>
              <div className="mb-1 px-3 text-[11px] font-bold tracking-widest text-muted uppercase">
                {t('settingsNav.' + group)}
              </div>
              {items.map((tab) => (
                <Link
                  key={tab}
                  to={'?tab=' + tab}
                  aria-current={tab === active ? 'page' : undefined}
                  className="my-0.5 block rounded-control px-3 py-2 text-sm leading-tight text-muted hover:bg-surface hover:text-ink aria-[current=page]:bg-accent/10 aria-[current=page]:font-bold aria-[current=page]:text-accent"
                >
                  {t(labels[tab])}
                </Link>
              ))}
            </div>
          ))}
        </div>
      </nav>
      <dialog
        ref={dialog}
        onClose={() => setQuery('')}
        aria-label={t('settingsNav.search')}
        className="fixed inset-x-0 top-[10dvh] mx-auto max-h-[75dvh] w-[min(34rem,92vw)] overflow-y-auto rounded-card border border-line bg-surface text-ink shadow-xl backdrop:bg-black/50"
      >
        <div className="sticky top-0 flex items-center gap-3 border-b border-line bg-surface p-4">
          <Search size={18} className="text-muted" aria-hidden="true" />
          <input
            ref={field}
            type="search"
            className="min-w-0 flex-1"
            placeholder={t('settingsNav.search')}
            aria-label={t('settingsNav.search')}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && results.length && !e.nativeEvent.isComposing)
                choose(results[0])
              if (e.key === 'ArrowDown') {
                e.preventDefault()
                dialog.current?.querySelector<HTMLButtonElement>('li button')?.focus()
              }
            }}
          />
          <button
            className="p-1 text-muted hover:text-ink"
            aria-label={t('settingsNav.close')}
            onClick={() => dialog.current?.close()}
          >
            <X size={18} />
          </button>
        </div>
        {results.length === 0 && (
          <p role="status" className="p-6 text-sm text-muted">
            {t('settingsNav.empty')}
          </p>
        )}
        <ul className="p-2">
          {results.map((tab) => (
            <li key={tab}>
              <button
                className="flex w-full items-center justify-between gap-4 rounded-control px-3 py-2.5 text-left hover:bg-bg focus:bg-bg"
                onClick={() => choose(tab)}
                onKeyDown={(e) => {
                  if (!['ArrowDown', 'ArrowUp'].includes(e.key)) return
                  e.preventDefault()
                  const row = e.currentTarget.parentElement
                  const sibling =
                    e.key === 'ArrowUp' ? row?.previousElementSibling : row?.nextElementSibling
                  ;(sibling?.querySelector('button') ?? field.current)?.focus()
                }}
              >
                <span>
                  <span className="block text-sm font-bold">{t(labels[tab])}</span>
                  <span className="text-xs text-muted">{t('settingsNav.hints.' + tab)}</span>
                </span>
                <ArrowRight size={16} className="shrink-0 text-muted" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      </dialog>
    </>
  )
}

export function SettingsHeading({ active }: { active: SettingsTab }) {
  const { t } = useTranslation()
  return (
    <header className="mb-5">
      <h2 className="font-display text-xl font-bold">{t(labels[active])}</h2>
      <p className="mt-1 text-sm text-muted">{t('settingsNav.hints.' + active)}</p>
    </header>
  )
}
