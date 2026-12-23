import { useQuery } from '@tanstack/react-query'
import { ExternalLink } from 'lucide-react'
import { useState } from 'react'
import { preference } from '../lib/preferences'
import { useTranslation } from 'react-i18next'
import { apiFetch, errorText } from '../lib/api'
import { pad } from '../lib/episodes'
import { formatDate, relativeTime } from '../lib/format'
import type { SeasonDetail, WatchState } from '../lib/types'

interface EpisodeInfo {
  number: number
  title: string
  overview: string
  air_date: string | null
  runtime: number | null
  has_file: boolean
  monitored: boolean
  finale: boolean
  source: 'tmdb' | 'media' | 'sonarr' | null
  /** Not in the interface language: the first choice had nothing for it. */
  fallback: boolean
}

interface EpisodeInfoView {
  language: string
  episodes: EpisodeInfo[]
  errors: string[]
  links: { tmdb?: string }
}

type Status = 'file' | 'missing' | 'future'

function status(episode: EpisodeInfo, now: Date): Status {
  if (episode.has_file) return 'file'
  return episode.air_date && new Date(episode.air_date) <= now ? 'missing' : 'future'
}

const TONE: Record<Status, string> = {
  file: 'border-accent text-accent',
  missing: 'border-sky text-sky',
  future: 'border-line text-muted',
}

function Row({
  episode,
  season,
  now,
  protectedText,
}: {
  episode: EpisodeInfo
  season: number
  now: Date
  protectedText: boolean
}) {
  const { t, i18n } = useTranslation()
  const state = status(episode, now)
  const [revealed, setRevealed] = useState(false)
  const hide = protectedText && !revealed
  const code = `S${pad(season)}E${pad(episode.number)}`
  return (
    <li className="border-t border-line first:border-t-0">
      <details className="group">
        <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1 px-1 py-2 hover:bg-bg">
          <span className="w-16 shrink-0 font-mono text-xs text-muted">{code}</span>
          <span
            className="min-w-0 flex-1 truncate font-medium"
            title={hide ? undefined : episode.title}
          >
            {hide ? t('view.hiddenTitle') : episode.title || t('episodes.untitled')}
          </span>
          {episode.finale && (
            <span className="rounded-full border border-gold px-2 py-0.5 text-xs text-gold">
              {t('episode.finale')}
            </span>
          )}
          <span className={`rounded-full border px-2 py-0.5 text-xs ${TONE[state]}`}>
            {t(`episode.${state}`)}
          </span>
          <span className="w-28 shrink-0 text-right text-xs text-muted">
            {episode.air_date ? formatDate(episode.air_date, i18n.language) : '–'}
          </span>
        </summary>
        <div className="flex flex-col gap-1 px-1 pb-3 pl-[4.75rem] text-sm">
          {protectedText && (
            <button
              type="button"
              className="w-fit py-1 text-accent underline"
              onClick={() => setRevealed(!revealed)}
            >
              {t(hide ? 'view.reveal' : 'view.cover')}
            </button>
          )}
          {!hide && (
            <p className={episode.overview ? '' : 'text-muted'}>
              {episode.overview || t('episodes.noText')}
            </p>
          )}
          <p className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
            {episode.air_date && (
              <span>
                {t('episodes.airs', { when: relativeTime(episode.air_date, i18n.language, now) })}
              </span>
            )}
            {episode.runtime && <span>{t('episodes.runtime', { count: episode.runtime })}</span>}
            {episode.source && <span>{t(`episodes.source.${episode.source}`)}</span>}
            {episode.fallback && <span className="text-sky">{t('episodes.fallback')}</span>}
          </p>
        </div>
      </details>
    </li>
  )
}

/** All episodes of a season with title, status, date and description, in the interface
 *  language where a source has it. Closed until opened; nothing is fetched before. */
export function EpisodeList({
  season,
  watch,
  now = new Date(),
}: {
  season: SeasonDetail
  watch?: Pick<WatchState, 'episodes' | 'watched_through'>
  now?: Date
}) {
  const { t, i18n } = useTranslation()
  const protect = preference('hideSpoilers', false)
  const [open, setOpen] = useState(false)
  const language = i18n.language === 'en' ? 'en' : 'de'
  const data = useQuery({
    queryKey: ['seasons', season.id, 'episodes', language],
    queryFn: () =>
      apiFetch<EpisodeInfoView>(`/api/v1/seasons/${season.id}/episodes?lang=${language}`),
    enabled: open,
  })
  const view = data.data
  return (
    <details
      className="mt-3 text-sm"
      open={open}
      onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}
    >
      <summary className="cursor-pointer text-muted hover:text-ink">
        {t('episodes.title', { count: season.episodes.length })}
      </summary>
      {data.isError && <p className="mt-2 text-bad">{errorText(t, data.error)}</p>}
      {data.isPending && open && <p className="mt-2 text-muted">{t('episodes.loading')}</p>}
      {view && (
        <div className="mt-2 flex flex-col gap-2">
          <ul>
            {view.episodes.map((episode) => (
              <Row
                key={season.id + '-' + episode.number}
                protectedText={
                  protect &&
                  !watch?.episodes[`${season.number}x${episode.number}`]?.length &&
                  !(
                    season.number > 0 &&
                    season.number * 100000 + episode.number <= (watch?.watched_through ?? 0)
                  )
                }
                episode={episode}
                season={season.number}
                now={now}
              />
            ))}
          </ul>
          <p className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
            {view.links.tmdb && (
              <a
                href={view.links.tmdb}
                target="_blank"
                rel="noreferrer noopener"
                className="inline-flex items-center gap-1 underline"
              >
                {t('episodes.openTmdb')}
                <ExternalLink size={12} aria-hidden="true" />
              </a>
            )}
            {view.errors.length > 0 && (
              <span className="text-bad">
                {t('episodes.errors', {
                  names: view.errors.map((n) => t(`episodes.source.${n}`)).join(', '),
                })}
              </span>
            )}
          </p>
        </div>
      )}
    </details>
  )
}
