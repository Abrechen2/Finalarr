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
  const panel = `season-count-${season.id}`
  return (
    <section className="rounded-card border border-line bg-surface p-4">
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
  const backTo = from && /^\/(series|watch|calendar|events)(\?|$)/.test(from) ? from : '/series'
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
        {backTo.startsWith('/series') ? t('series.back') : t('view.back')}
      </Link>
      {details.fanart_url && (
        <img
          src={details.fanart_url}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          className="mb-4 h-32 w-full rounded-card border border-line object-cover opacity-60 sm:h-44"
        />
      )}
      <div className="mb-6 flex flex-wrap gap-4">
        <Poster url={series.poster_url} size="lg" />
        <div className="flex min-w-0 flex-1 flex-col gap-3 [overflow-wrap:anywhere] max-sm:[&_h1]:text-2xl">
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
          {details.overview && <p className="max-w-prose text-sm">{details.overview}</p>}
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
      {/* Wide screens: what you wait for and watch on the left, news beside it. */}
      <div className="min-[1400px]:grid min-[1400px]:grid-cols-2 min-[1400px]:gap-4">
        <div>
          <WaitingCard waiting={series.waiting} />
          <WatchPanel series={series} />
          <SeriesExtras seriesId={series.id} title={series.title} />
        </div>
        <details className="mb-4 self-start rounded-card border border-line bg-surface p-4">
          <summary className="cursor-pointer font-bold">{t('view.news')}</summary>
          <SeriesNews seriesId={series.id} />
        </details>
      </div>
      <div className="flex flex-col gap-3">
        {seasons.map((season) => (
          <SeasonSection key={season.id} series={series} season={season} />
        ))}
      </div>
    </>
  )
}
