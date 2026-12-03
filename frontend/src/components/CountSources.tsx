import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { apiFetch, errorText } from '../lib/api'
import { formatDate } from '../lib/format'
import type { SeasonDetail } from '../lib/types'

type SourceName = 'sonarr' | 'anilist' | 'tvmaze' | 'tmdb' | 'trakt' | 'override'

interface SourceRow {
  source: SourceName
  count: number | null
  url?: string | null
  detail?: {
    listed: number
    unmonitored?: number
    aired: number
    on_disk: number
    finale: number | null
  }
  entries?: {
    id: number
    title: string | null
    episodes: number | null
    status: string | null
    format?: string | null
    start?: string | null
    url: string
  }[]
  parts?: { index: number; from: number; to: number; title: string }[]
}

interface CountSourcesView {
  expected: number | null
  expected_source: string | null
  disputed: boolean
  last_evaluated_at: string | null
  sources: SourceRow[]
}

const OPEN_LINK =
  'inline-flex items-center gap-1 rounded-control border border-line px-2.5 py-1 text-xs hover:border-accent'

function OpenLink({ href, label }: { href: string; label: string }) {
  return (
    <a href={href} target="_blank" rel="noreferrer noopener" className={OPEN_LINK}>
      {label}
      <ExternalLink size={12} aria-hidden="true" />
    </a>
  )
}

function SonarrFacts({ row }: { row: SourceRow }) {
  const { t } = useTranslation()
  const d = row.detail
  if (!d) return null
  return (
    <ul className="flex flex-col gap-0.5 text-muted">
      <li>{t('count.aired', { count: d.aired })}</li>
      <li>{t('count.onDisk', { count: d.on_disk })}</li>
      {d.finale !== null && <li>{t('count.sonarrFinale', { n: d.finale })}</li>}
      {Boolean(d.unmonitored) && (
        <li className="text-sky">{t('count.unmonitored', { count: d.unmonitored })}</li>
      )}
    </ul>
  )
}

function AnilistFacts({ row, language }: { row: SourceRow; language: string }) {
  const { t } = useTranslation()
  return (
    <>
      {row.entries && row.entries.length > 0 && (
        <ul className="flex flex-col gap-2">
          {row.entries.map((entry) => (
            <li key={entry.id} className="flex flex-col gap-0.5">
              <span className="font-medium">
                {entry.title ?? t('count.anilistEntryUnknown', { id: entry.id })}
              </span>
              <span className="text-xs text-muted">
                {[
                  entry.format,
                  t('count.episodesOf', { count: entry.episodes ?? t('count.unknownCount') }),
                  entry.status
                    ? t(`count.status.${entry.status}`, { defaultValue: entry.status })
                    : null,
                  entry.start
                    ? t('count.startsOn', { date: formatDate(entry.start, language) })
                    : null,
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </span>
              <span>
                <OpenLink href={entry.url} label={t('count.openOn', { name: 'AniList' })} />
              </span>
            </li>
          ))}
        </ul>
      )}
      {row.parts && row.parts.length > 0 && (
        <ul className="text-xs text-muted">
          {row.parts.map((part) => (
            <li key={part.index}>{t('count.part', part)}</li>
          ))}
        </ul>
      )}
    </>
  )
}

function SourceCard({
  row,
  used,
  language,
  onChoose,
  busy,
}: {
  row: SourceRow
  used: boolean
  language: string
  /** Set (a number) or take back (null) the count Finalarr goes with. */
  onChoose: (count: number | null) => void
  busy: boolean
}) {
  const { t } = useTranslation()
  const shown = row.source === 'sonarr' && row.detail ? row.detail.listed : row.count
  // Sonarr's own list may be longer than what Finalarr counts (unmonitored episodes).
  const counted =
    row.source === 'sonarr' && row.detail && row.count !== row.detail.listed ? row.count : null
  return (
    <li
      className={`flex flex-col gap-2 rounded-card border p-3 ${used ? 'border-accent' : 'border-line'}`}
    >
      <div className="flex items-start justify-between gap-2">
        <h4 className="font-medium">{t(`count.names.${row.source}`)}</h4>
        {used && (
          <span className="rounded-full border border-accent px-2 py-0.5 text-xs text-accent">
            {t('count.used')}
          </span>
        )}
      </div>
      <p className="text-xs text-muted">{t(`count.about.${row.source}`)}</p>
      <p className="font-display text-2xl font-bold">
        {shown ?? t('count.unknownCount')}
        <span className="ml-1 text-sm font-normal text-muted">{t('count.episodesUnit')}</span>
      </p>
      {counted !== null && (
        <p className="text-xs text-muted">{t('count.counted', { count: counted })}</p>
      )}
      {row.source === 'sonarr' && <SonarrFacts row={row} />}
      {row.source === 'anilist' && <AnilistFacts row={row} language={language} />}
      {row.source === 'override' ? (
        <button type="button" className={OPEN_LINK} disabled={busy} onClick={() => onChoose(null)}>
          {t('count.undo')}
        </button>
      ) : (
        !used &&
        shown !== null &&
        shown >= 1 && (
          <span className="flex flex-col items-start gap-1">
            <button
              type="button"
              className="rounded-control border border-accent px-2.5 py-1 text-xs font-bold text-accent hover:bg-bg disabled:opacity-60"
              disabled={busy}
              onClick={() => onChoose(shown)}
            >
              {t('count.useThis')}
            </button>
            <span className="text-xs text-muted">{t('count.useThisHint', { count: shown })}</span>
          </span>
        )
      )}
      {row.url && row.source !== 'anilist' && (
        <span>
          <OpenLink
            href={row.url}
            label={t('count.openOn', { name: t(`count.names.${row.source}`) })}
          />
        </span>
      )}
    </li>
  )
}

/** Where a season's episode count comes from: what Finalarr uses and why, then one card
 *  per source with its number, a few plain facts and a link to look it up there. */
export function CountSources({ seriesId, season }: { seriesId: number; season: SeasonDetail }) {
  const { t, i18n } = useTranslation()
  const client = useQueryClient()
  const choose = useMutation({
    mutationFn: (expected_override: number | null) =>
      apiFetch(`/api/v1/seasons/${season.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ expected_override }),
      }),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['series', 'detail', seriesId] }),
        client.invalidateQueries({ queryKey: ['seasons', season.id, 'count-sources'] }),
      ]),
  })
  const data = useQuery({
    queryKey: ['seasons', season.id, 'count-sources'],
    queryFn: () => apiFetch<CountSourcesView>(`/api/v1/seasons/${season.id}/count-sources`),
  })
  const view = data.data
  return (
    <div className="flex flex-col gap-3 text-sm">
      <h3 className="font-display font-semibold">{t('count.title')}</h3>
      {data.isError && <p className="text-bad">{errorText(t, data.error)}</p>}
      {choose.isError && <p className="text-bad">{errorText(t, choose.error)}</p>}
      {view && (
        <>
          <div className="rounded-card bg-bg p-3">
            <p className="font-bold">
              {view.expected && view.expected_source
                ? t('count.decision', { n: view.expected })
                : t('count.decisionUnknown')}
            </p>
            <p className="text-muted">
              {view.expected && view.expected_source
                ? t('count.decisionSource', {
                    source: t(`season.source.${view.expected_source}`),
                  })
                : t('count.decisionUnknownHint')}
            </p>
            {view.disputed && <p className="mt-1 text-bad">{t('count.disputedHint')}</p>}
          </div>
          <ul className="grid gap-3 min-[700px]:grid-cols-2 min-[1200px]:grid-cols-3">
            {view.sources.map((row) => (
              <SourceCard
                key={row.source}
                row={row}
                used={row.source === view.expected_source}
                language={i18n.language}
                onChoose={(count) => choose.mutate(count)}
                busy={choose.isPending}
              />
            ))}
          </ul>
          {view.last_evaluated_at && (
            <p className="text-xs text-muted">
              {t('count.checked', {
                time: formatDate(view.last_evaluated_at, i18n.language, true),
              })}
            </p>
          )}
        </>
      )}
    </div>
  )
}
