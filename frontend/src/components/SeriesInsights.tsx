import { Star, Clock3 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { usePreference } from '../lib/preferences'
import { remainingTime, seasonBreaks } from '../lib/seriesInsights'
import { episodeCode } from '../lib/seriesHighlights'
import { formatDate } from '../lib/format'
import { Poster } from './Poster'
import type { SeriesDetail, SeasonDetail } from '../lib/types'

export function Rating({ series }: { series: SeriesDetail }) {
  const { t } = useTranslation()
  const [score, setScore] = usePreference('rating.' + series.instance_id + '.' + series.id, 0)
  return (
    <div
      role="group"
      aria-label={t('insights.rating')}
      title={t('insights.rating')}
      className="flex flex-wrap items-center gap-1"
    >
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          type="button"
          className={'p-1 ' + (score >= n ? 'text-gold' : 'text-muted hover:text-gold')}
          aria-label={t('insights.stars', { n })}
          aria-pressed={score === n}
          onClick={() => setScore(score === n ? 0 : n)}
          key={n}
        >
          <Star size={18} fill={score >= n ? 'currentColor' : 'none'} />
        </button>
      ))}
      <span className="text-xs text-muted">{score ? score + '/5' : t('insights.rating')}</span>
    </div>
  )
}

export function Remaining({ series }: { series: SeriesDetail }) {
  const { t } = useTranslation()
  const { left, available, minutes, tracking } = remainingTime(series)
  if (!left) return null
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
      <Clock3 size={15} aria-hidden="true" />
      <strong>{t(tracking ? 'insights.remaining' : 'insights.total')}</strong>
      {minutes > 0 && (
        <span>
          {minutes >= 60
            ? t('focus.hours', { hours: Math.floor(minutes / 60), minutes: minutes % 60 })
            : t('focus.minutes', { minutes })}
        </span>
      )}
      <span className="text-xs text-muted">{t('insights.count', { count: left, available })}</span>
    </p>
  )
}

export function Breaks({ season, anime }: { season: SeasonDetail; anime: boolean }) {
  const { t, i18n } = useTranslation()
  if (!season.number) return null
  return (
    <>
      {seasonBreaks(season, anime).map((b) => (
        <p
          key={b.from}
          className="my-2 rounded-control border-l-2 border-gold bg-bg px-3 py-2 text-sm"
        >
          <strong>{t(b.possible ? 'insights.split' : 'insights.pause')}</strong> ·{' '}
          {t('insights.gap', { ...b, date: formatDate(b.date, i18n.language) })}
        </p>
      ))}
    </>
  )
}

export function Similar({ series }: { series: SeriesDetail }) {
  const { t } = useTranslation()
  if (!series.similar?.length) return null
  return (
    <section className="mb-4 rounded-card border border-line bg-surface p-4">
      <h2 className="mb-3 font-display font-semibold">{t('insights.similar')}</h2>
      {series.similar.map((show) => (
        <Link
          className="flex min-w-0 items-center gap-3 py-2 hover:text-accent"
          key={show.id}
          to={'/series/' + show.id}
          state={{ from: '/series/' + series.id }}
        >
          <Poster url={show.poster_url} />
          <span className="min-w-0">
            <span className="block truncate text-sm font-bold">{show.title}</span>
            <span className="text-xs text-muted">{show.genres.join(' · ')}</span>
          </span>
        </Link>
      ))}
    </section>
  )
}

export function Timeline({ series }: { series: SeriesDetail }) {
  const { t, i18n } = useTranslation()
  const [kind, setKind] = useState('all')
  const [season, setSeason] = useState('')
  const [limit, setLimit] = useState(15)
  const [now] = useState(() => Date.now())
  if (!series.timeline?.length) return null
  const events = series.timeline.filter(
    (e) => (kind === 'all' || e.kind === kind) && (season === '' || String(e.season) === season),
  )
  const input = 'min-w-0 rounded-control border border-line bg-bg p-2 text-sm'
  return (
    <details className="rounded-card border border-line bg-surface p-4">
      <summary className="cursor-pointer font-display font-semibold">
        {t('insights.timeline')}
      </summary>
      <p className="mt-2 text-xs text-muted">{t('insights.hint')}</p>
      <div className="my-3 flex flex-wrap gap-2">
        <select
          aria-label={t('insights.timeline')}
          className={input}
          value={kind}
          onChange={(e) => {
            setKind(e.target.value)
            setLimit(15)
          }}
        >
          {['all', 'air', 'import', 'reported', 'watched'].map((value) => (
            <option key={value} value={value}>
              {t('insights.' + value)}
            </option>
          ))}
        </select>
        <select
          aria-label={t('focus.seasons')}
          className={input}
          value={season}
          onChange={(e) => {
            setSeason(e.target.value)
            setLimit(15)
          }}
        >
          <option value="">{t('insights.seasons')}</option>
          {series.seasons.map((s) => (
            <option key={s.id} value={s.number}>
              {s.number ? t('season.title', { n: s.number }) : t('season.specials')}
            </option>
          ))}
        </select>
      </div>
      {!events.length && <p className="text-sm text-muted">{t('tracker.none')}</p>}
      <ol>
        {events.slice(0, limit).map((e) => {
          const code = episodeCode(e.season, e.episode)
          const date = e.kind === 'watched' ? e.at + 'T12:00:00' : e.at
          return (
            <li
              className="flex flex-wrap items-center gap-2 border-t border-line py-2 text-sm"
              key={code + e.kind}
            >
              <a className="font-mono text-accent" href={'#episode-' + code}>
                {code}
              </a>
              {t('insights.' + (e.kind === 'air' && Date.parse(e.at) > now ? 'scheduled' : e.kind))}
              <time className="ml-auto text-xs text-muted" dateTime={e.at}>
                {formatDate(date, i18n.language, e.kind !== 'watched')}
              </time>
            </li>
          )
        })}
      </ol>
      {events.length > limit && (
        <button className="mt-2 text-sm text-accent" onClick={() => setLimit(limit + 30)}>
          {t('insights.more')}
        </button>
      )}
    </details>
  )
}
