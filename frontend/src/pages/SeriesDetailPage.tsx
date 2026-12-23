import { Breaks, Remaining, Rating, Similar, Timeline } from '../components/SeriesInsights'
import { SeriesHighlights } from '../components/SeriesHighlights'
import { seenEpisode, seriesHighlights } from '../lib/seriesHighlights'
import { ArrowLeft, ChevronDown, ExternalLink } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useParams } from 'react-router'
import { PageTitle } from '../components/EmptyState'
import { AnilistPicker } from '../components/AnilistPicker'
import { SeasonCheck } from '../components/SeasonCheck'
import { SeasonParts } from '../components/SeasonParts'
import { SeriesExtras } from '../components/SeriesExtras'
import { SeriesNews } from '../components/SeriesNews'
import { WaitingCard } from '../components/WaitingCard'
import { WatchPanel } from '../components/WatchPanel'
import { SeasonOverride } from '../components/SeasonOverride'
import { Toggle } from '../components/Toggle'
import { CountSources } from '../components/CountSources'
import { EpisodeList } from '../components/EpisodeList'
import { WatchCorrector } from '../components/WatchCorrector'
import { FollowToggle } from '../components/FollowToggle'
import { Poster } from '../components/Poster'
import { StateBadge } from '../components/StateBadge'
import { apiFetch, errorKey } from '../lib/api'
import { useScrollToTop } from '../lib/scroll'
import { useSeriesDetail, useSeriesPatch } from '../lib/series'
import type { SeasonDetail, SeriesDetail, SeriesDetails } from '../lib/types'

const NO_DETAILS: SeriesDetails = {
  overview: '',
  network: '',
  runtime: null,
  genres: [],
  fanart_url: null,
}

function SeasonSection({ series, season }: { series: SeriesDetail; season: SeasonDetail }) {
  const { t, i18n } = useTranslation()
  const title = season.number === 0 ? t('season.specials') : t('season.title', { n: season.number })
  // Where the count comes from, setting it by hand and "check now": behind the count,
  // closed like everything else until asked for.
  const [countOpen, setCountOpen] = useState(false)
  const seen = season.episodes.filter((e) => seenEpisode(series, season.number, e)).length
  const total = season.expected ?? season.episodes.length
  const meters = [{ label: t('focus.available'), n: season.have, tone: 'bg-accent' }]
  if (series.watch?.enabled) meters.push({ label: t('watch.title'), n: seen, tone: 'bg-ok' })
  const panel = `season-count-${season.id}`
  return (
    <section
      id={'season-' + season.number}
      className="min-w-0 scroll-mt-20 rounded-card border border-line bg-surface p-4 sm:p-5"
    >
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h2 className="font-display font-semibold">{title}</h2>
        <StateBadge state={season.state} disputed={season.disputed} />
        <button
          type="button"
          aria-expanded={countOpen}
          aria-controls={panel}
          aria-label={t('season.countButton', {
            title,
            have: season.have,
            expected: season.expected ?? '?',
          })}
          title={t('count.title')}
          onClick={() => setCountOpen(!countOpen)}
          className={`inline-flex items-center gap-1 rounded-control border px-2 py-0.5 text-sm font-bold ${countOpen ? 'border-accent' : 'border-line hover:border-accent'}`}
        >
          {season.have}/{season.expected ?? '?'}
          <ChevronDown
            size={14}
            aria-hidden="true"
            className={`text-muted transition-transform ${countOpen ? 'rotate-180' : ''}`}
          />
        </button>
      </div>
      <p className="mb-3 text-sm text-muted">
        {season.expected && season.expected_source
          ? t('season.expected', {
              n: season.expected,
              source: t(`season.source.${season.expected_source}`),
            })
          : t('season.expectedUnknown')}
      </p>
      {season.disputed && (
        <p role="note" className="mb-3 rounded-card border border-bad px-3 py-2 text-sm text-bad">
          {season.anilist_count === null && season.external_count
            ? t('season.disputedExternal', {
                sonarr: season.episodes.length,
                other: season.external_count,
                source: t(`season.source.${season.external_source ?? 'tvmaze'}`),
              })
            : t('season.disputed', {
                sonarr: season.episodes.length,
                anilist: season.anilist_count,
              })}
        </p>
      )}
      {season.state === 'unknown' && season.episodes.length === 0 && (
        <p className="mb-3 text-sm text-muted">
          {t('season.tvdbMissing')}
          {season.anilist_start &&
            ` ${t('anilist.startsOn', { date: new Date(season.anilist_start).toLocaleDateString(i18n.language === 'en' ? 'en-GB' : 'de-DE') })}`}
        </p>
      )}
      {total > 0 && (
        <div className="mb-4 grid gap-2 text-xs text-muted">
          {meters.map(({ label, n, tone }) => (
            <div key={label} className="flex items-center gap-2">
              <span className="w-20 shrink-0">{label}</span>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-bg">
                <div
                  className={'h-full rounded-full ' + tone}
                  style={{ width: Math.min(100, (n * 100) / total) + '%' }}
                />
              </div>
              <span className="min-w-12 text-right font-mono">
                {n}/{season.expected ?? '?'}
              </span>
            </div>
          ))}
        </div>
      )}
      <Breaks season={season} anime={series.series_type === 'anime'} />
      {countOpen && (
        <div id={panel} className="mb-3 flex flex-col gap-3 rounded-card border border-line p-3">
          {season.number > 0 && <CountSources seriesId={series.id} season={season} />}
          {series.followed && season.number > 0 && (
            <SeasonOverride seriesId={series.id} season={season} />
          )}
          {series.followed && <SeasonCheck seasonId={season.id} title={series.title} />}
        </div>
      )}
      {season.episodes.length > 0 && <WatchCorrector series={series} season={season} />}
      {season.episodes.length > 0 && <EpisodeList season={season} watch={series.watch} />}
      <SeasonParts seriesId={series.id} season={season} />
      {series.followed && series.series_type === 'anime' && season.number > 0 && (
        <AnilistPicker seriesId={series.id} seriesTitle={series.title} season={season} />
      )}
    </section>
  )
}

export function SeriesDetailPage() {
  const { t } = useTranslation()
  const id = Number(useParams().id)
  const detail = useSeriesDetail(id)
  const patch = useSeriesPatch()
  const settings = useQuery({
    queryKey: ['settings'],
    queryFn: () => apiFetch<{ specials_enabled?: boolean }>('/api/v1/settings'),
  })
  const specialsEnabled = settings.data?.specials_enabled !== false
  // Back to the list as it was: same filters (from the link) and, there, same position.
  const from = (useLocation().state as { from?: string } | null)?.from
  const backTo =
    from && (/^\/(series|watch|calendar|events)(\?|$)/.test(from) || /^\/series\/\d+$/.test(from))
      ? from
      : '/series'
  useScrollToTop(String(id))

  if (detail.isError) {
    return (
      <p role="alert" className="text-sm text-bad">
        {t(errorKey(detail.error))}
      </p>
    )
  }
  if (!detail.data) return null
  const series = detail.data
  const info = seriesHighlights(series)
  const details = series.details ?? NO_DETAILS
  const seasons = [...series.seasons].sort(
    (a, b) => (a.number === 0 ? 1 : 0) - (b.number === 0 ? 1 : 0) || b.number - a.number,
  )

  return (
    <>
      <Link
        to={backTo}
        className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
      >
        <ArrowLeft size={16} aria-hidden="true" />
        {/^\/series(\?|$)/.test(backTo) ? t('series.back') : t('view.back')}
      </Link>
      <div className="relative isolate mb-4 flex gap-3 overflow-hidden rounded-card border border-line bg-surface p-4 sm:gap-6 sm:p-5">
        {details.fanart_url && (
          <>
            <img
              src={details.fanart_url}
              alt=""
              referrerPolicy="no-referrer"
              className="absolute inset-0 -z-20 h-full w-full object-cover opacity-65"
            />
            <div className="absolute inset-0 -z-10 bg-gradient-to-r from-surface via-surface/95 to-surface/50" />
          </>
        )}
        <Poster url={series.poster_url} size="lg" />
        <div className="flex min-w-0 max-w-3xl flex-1 flex-col justify-center gap-2 sm:gap-3 [overflow-wrap:anywhere] max-sm:[&_h1]:text-2xl">
          <PageTitle>{series.title}</PageTitle>
          <p className="-mt-4 text-sm text-muted">
            {[
              series.year,
              series.series_type === 'anime' ? t('series.typeAnime') : t('series.typeStandard'),
              details.network,
              details.runtime && t('series.runtime', { n: details.runtime }),
              details.genres.slice(0, 3).join(', '),
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
          <Rating key={series.id} series={series} />
          <Remaining series={series} />
          {details.overview && (
            <details className="text-sm">
              <summary className="cursor-pointer text-muted">{t('focus.about')}</summary>
              <p className="mt-2 max-w-prose">{details.overview}</p>
            </details>
          )}
          <div className="flex flex-wrap gap-2">
            <FollowToggle
              followed={series.followed}
              busy={patch.isPending}
              onChange={(followed) => patch.mutate({ id: series.id, followed })}
            />
            <a
              href={series.sonarr_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-card border border-line px-3 py-1.5 text-sm text-muted hover:text-ink"
            >
              <ExternalLink size={16} aria-hidden="true" />
              {t('series.openInSonarr')}
            </a>
            {series.library_links?.map((link) => (
              <a
                href={link.url}
                key={link.name}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-card border border-line px-3 py-1.5 text-sm text-accent"
              >
                <ExternalLink size={16} aria-hidden="true" />
                {link.name}
              </a>
            ))}
          </div>
          {!series.followed && <p className="text-sm text-muted">{t('season.notFollowed')}</p>}
          {series.followed && (
            <details>
              <summary className="cursor-pointer text-sm text-muted">{t('rules.series')}</summary>
              <fieldset>
                <legend className="sr-only">{t('rules.series')}</legend>
                {specialsEnabled && (
                  <Toggle
                    label={t('rules.includeSpecials')}
                    checked={series.include_specials}
                    disabled={patch.isPending}
                    onChange={(include_specials) =>
                      patch.mutate({ id: series.id, include_specials })
                    }
                  />
                )}
                <Toggle
                  label={t('rules.respectMonitoring')}
                  checked={series.respect_monitoring}
                  disabled={patch.isPending}
                  onChange={(respect_monitoring) =>
                    patch.mutate({ id: series.id, respect_monitoring })
                  }
                />
                <Toggle
                  label={t('calendar.seriesSwitch')}
                  checked={series.calendar}
                  disabled={patch.isPending}
                  onChange={(calendar) => patch.mutate({ id: series.id, calendar })}
                />
              </fieldset>
            </details>
          )}
        </div>
      </div>
      <SeriesHighlights series={series} info={info} />
      <div className="grid items-start gap-4 min-[1240px]:grid-cols-[minmax(0,1.9fr)_minmax(320px,1fr)]">
        <aside className="min-w-0 min-[1240px]:col-start-2 min-[1240px]:row-start-1 max-[1239px]:order-last">
          <WaitingCard waiting={series.waiting} />
          <WatchPanel series={series} blockedBy={info.waitingFor?.code} />
          <SeriesExtras seriesId={series.id} title={series.title} />
          <details className="mb-4 rounded-card border border-line bg-surface p-4">
            <summary className="cursor-pointer font-bold">{t('view.news')}</summary>
            <SeriesNews seriesId={series.id} />
          </details>
          <Similar series={series} />
        </aside>
        <div className="grid min-w-0 gap-3 min-[1240px]:col-start-1 min-[1240px]:row-start-1">
          <Timeline key={series.id} series={series} />
          {seasons.length > 1 && (
            <nav aria-label={t('focus.seasons')} className="flex flex-wrap gap-2">
              {seasons.map((season) => (
                <a
                  key={season.id}
                  className="rounded-control border border-line bg-surface px-3 py-2 text-xs font-medium hover:border-accent"
                  href={'#season-' + season.number}
                >
                  {season.number === 0
                    ? t('season.specials')
                    : t('season.title', { n: season.number })}
                </a>
              ))}
            </nav>
          )}
          {seasons.map((season) => (
            <SeasonSection key={season.id} series={series} season={season} />
          ))}
        </div>
      </div>
    </>
  )
}
