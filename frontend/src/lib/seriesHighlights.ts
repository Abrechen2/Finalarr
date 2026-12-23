import { episodeCell, isSeasonFinale, pad } from './episodes'
import type { SeriesDetail, EpisodeDetail } from './types'

export function episodeCode(season: number, episode: number) {
  return 'S' + pad(season) + 'E' + pad(episode)
}

export function seriesHighlights(series: SeriesDetail, now = new Date()) {
  const order = (s: number, n: number) => s * 100000 + n
  const watched = series.watch?.enabled ? series.watch : undefined
  let last = watched?.watched_through ?? 0
  for (const [key, viewers] of Object.entries(watched?.episodes ?? {})) {
    const [s, n] = key.split('x').map(Number)
    if (s > 0 && viewers.length) last = Math.max(last, order(s, n))
  }
  const episodes = series.seasons
    .filter((s) => s.number > 0)
    .flatMap((s) =>
      s.episodes.map((episode) => ({
        episode,
        season: s.number,
        position: order(s.number, episode.number),
        code: episodeCode(s.number, episode.number),
        included: !series.respect_monitoring || episode.monitored,
        state: episodeCell(episode, now),
      })),
    )
    .sort((a, b) => a.position - b.position)
  const available = episodes.filter((e) => e.episode.has_file && e.position > last)
  const gaps = episodes.filter((e) => e.included && e.state === 'missing')
  const candidate = available[0]
  const gap = episodes.find((e) => e.position > last && e.included && !e.episode.has_file)
  const blocked = !!gap && (!candidate || gap.position < candidate.position)
  const next = blocked ? undefined : candidate
  const upcoming = episodes
    .filter((e) => e.episode.air_date && new Date(e.episode.air_date) > now)
    .sort((a, b) => Date.parse(a.episode.air_date!) - Date.parse(b.episode.air_date!))
  const finale = upcoming.find((e) => isSeasonFinale(e.episode))
  const playable = available.filter((e) => !gap || e.position < gap.position)
  return {
    next,
    gap: blocked && gap.state === 'missing' ? gap : gaps[0],
    waitingFor: blocked ? gap : undefined,
    gaps,
    blocked,
    airing:
      blocked && gap.state === 'future' && gap.episode.air_date ? gap : (finale ?? upcoming[0]),
    started: last > 0,
    playable,
  }
}

export function seenEpisode(series: SeriesDetail, season: number, e: EpisodeDetail) {
  const watch = series.watch
  return (
    !!watch?.enabled &&
    (!!watch.episodes[season + 'x' + e.number]?.length ||
      (season > 0 && season * 100000 + e.number <= (watch.watched_through ?? 0)))
  )
}
