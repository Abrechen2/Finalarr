import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { EmptyState, PageTitle } from '../components/EmptyState'
import { apiFetch, errorText } from '../lib/api'
import { formatDate } from '../lib/format'

export type FindingType =
  'unknown_episode' | 'duplicate' | 'untracked' | 'unknown_folder' | 'suspect_series' | 'gap'

export interface Finding {
  id: number
  type: FindingType
  series_id: number | null
  title: string
  season: number | null
  items: string[]
  details: { minutes?: number; expected?: number }
  first_seen: string
  ignored: boolean
}

export interface LibraryCheck {
  instance: string
  running: boolean
  finished_at: string | null
  error: string | null
  checked: number | null
  failed: number
}

interface Library {
  findings: Finding[]
  checks: LibraryCheck[]
}

const LIBRARY_KEY = ['library']
const POLL_WHILE_RUNNING_MS = 5000
const button =
  'rounded-card border border-line px-3 py-1.5 text-sm text-muted hover:text-ink disabled:opacity-60'

function explain(t: TFunction, f: Finding): string {
  if (f.type === 'suspect_series' && f.details.minutes)
    return t('library.runtime', { minutes: f.details.minutes, expected: f.details.expected })
  if (f.type === 'suspect_series') return t('library.foreignTitle')
  const text = t(`library.explain.${f.type}`, { count: f.items.length })
  return f.season === null ? text : `${t('library.season', { n: f.season })}: ${text}`
}

function FindingRow({ finding }: { finding: Finding }) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const ignore = useMutation({
    mutationFn: () =>
      apiFetch(`/api/v1/library/findings/${finding.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ ignored: !finding.ignored }),
      }),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: LIBRARY_KEY }),
        client.invalidateQueries({ queryKey: ['dashboard'] }),
      ]),
  })
  const listed = finding.type !== 'unknown_folder' && !finding.details.minutes
  const label = t(finding.ignored ? 'library.restore' : 'library.ignore')
  return (
    <li className="flex items-start justify-between gap-3 rounded-card border border-line bg-surface p-3">
      <div className="min-w-0 [overflow-wrap:anywhere]">
        <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
          {finding.series_id ? (
            <Link to={`/series/${finding.series_id}`} className="hover:text-accent">
              {finding.title}
            </Link>
          ) : (
            finding.title
          )}
          <span className="rounded-control border border-line px-2 py-0.5 text-xs font-normal text-muted">
            {t(`library.types.${finding.type}`)}
          </span>
        </p>
        <p className="mt-1 text-sm text-muted">{explain(t, finding)}</p>
        {listed && (
          <details className="mt-1 text-xs text-muted">
            <summary className="cursor-pointer hover:text-ink">
              {t('library.show', { count: finding.items.length })}
            </summary>
            <ul className="mt-1 space-y-0.5 font-mono">
              {finding.items.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </details>
        )}
        {ignore.isError && (
          <p role="alert" className="mt-1 text-xs text-bad">
            {errorText(t, ignore.error)}
          </p>
        )}
      </div>
      <button
        type="button"
        className={`${button} shrink-0`}
        aria-label={`${label}: ${finding.title}`}
        disabled={ignore.isPending}
        onClick={() => ignore.mutate()}
      >
        {label}
      </button>
    </li>
  )
}

function CheckStatus({ check, named }: { check: LibraryCheck; named: boolean }) {
  const { t, i18n } = useTranslation()
  const parts = [
    check.running && t('library.running'),
    check.finished_at &&
      t('library.finished', { when: formatDate(check.finished_at, i18n.language, true) }),
    check.checked !== null && t('library.checked', { count: check.checked }),
  ].filter(Boolean)
  return (
    <div className="text-sm text-muted">
      <p>
        {named && `${check.instance}: `}
        {parts.join(' · ')}
      </p>
      {check.failed > 0 && <p>{t('library.failed', { count: check.failed })}</p>}
      {check.error && <p className="text-bad">{t('library.error', { error: check.error })}</p>}
    </div>
  )
}

/** Where Sonarr, the files and the series entry disagree. Report only. */
export function LibraryPage() {
  const { t } = useTranslation()
  const client = useQueryClient()
  const library = useQuery({
    queryKey: LIBRARY_KEY,
    queryFn: () => apiFetch<Library>('/api/v1/library'),
    refetchInterval: (query) =>
      query.state.data?.checks.some((c) => c.running) ? POLL_WHILE_RUNNING_MS : false,
  })
  const start = useMutation({
    mutationFn: () => apiFetch('/api/v1/library/check', { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: LIBRARY_KEY }),
  })
  const checks = library.data?.checks ?? []
  const all = library.data?.findings ?? []
  const open = all.filter((f) => !f.ignored && f.type !== 'gap')
  const hints = all.filter((f) => !f.ignored && f.type === 'gap')
  const ignored = all.filter((f) => f.ignored)
  const error = library.error ?? start.error
  const everChecked = checks.some((c) => c.checked !== null)
  return (
    <>
      <PageTitle>{t('library.title')}</PageTitle>
      <p className="mb-4 max-w-prose text-sm text-muted">{t('library.intro')}</p>
      <div className="mb-6 flex flex-wrap items-center gap-4">
        <button
          type="button"
          className={button}
          disabled={!checks.length || start.isPending || checks.some((c) => c.running)}
          onClick={() => start.mutate()}
        >
          {t('library.start')}
        </button>
        <div role="status">
          {checks.map((c) => (
            <CheckStatus key={c.instance} check={c} named={checks.length > 1} />
          ))}
        </div>
      </div>
      {error && (
        <p role="alert" className="mb-4 text-sm text-bad">
          {errorText(t, error)}
        </p>
      )}
      {library.isSuccess && !checks.length && (
        <EmptyState title={t('library.noSonarr')}>{t('library.noSonarrHint')}</EmptyState>
      )}
      {everChecked && open.length === 0 && (
        <EmptyState title={t('library.clean')}>{t('library.cleanHint')}</EmptyState>
      )}
      {open.length > 0 && (
        <section aria-labelledby="findings">
          <h2 id="findings" className="mb-3 font-bold">
            {t('library.findings')} · {open.length}
          </h2>
          <ul className="flex flex-col gap-2">
            {open.map((f) => (
              <FindingRow key={f.id} finding={f} />
            ))}
          </ul>
        </section>
      )}
      {hints.length > 0 && (
        <section aria-labelledby="hints" className="mt-8">
          <h2 id="hints" className="font-bold">
            {t('library.hints')} · {hints.length}
          </h2>
          <p className="mb-3 max-w-prose text-sm text-muted">{t('library.hintsIntro')}</p>
          <ul className="flex flex-col gap-2">
            {hints.map((f) => (
              <FindingRow key={f.id} finding={f} />
            ))}
          </ul>
        </section>
      )}
      {ignored.length > 0 && (
        <details className="mt-8">
          <summary className="cursor-pointer text-sm text-muted hover:text-ink">
            {t('library.ignored')} · {ignored.length}
          </summary>
          <ul className="mt-3 flex flex-col gap-2">
            {ignored.map((f) => (
              <FindingRow key={f.id} finding={f} />
            ))}
          </ul>
        </details>
      )}
    </>
  )
}
