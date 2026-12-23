import { seenEpisode } from './seriesHighlights'
import type { SeriesDetail, SeasonDetail } from './types'

export function seasonBreaks(season: SeasonDetail, anime: boolean) {
  const episodes = [...season.episodes].sort((a, b) => a.number - b.number)
  const breaks = []
  for (let i = 1; i < episodes.length; i++) {
    const prev = episodes[i - 1],
      next = episodes[i]
    if (!prev.air_date || !next.air_date || next.number !== prev.number + 1) continue
    const days = Math.round((Date.parse(next.air_date) - Date.parse(prev.air_date)) / 86400000)
    if (days >= 21)
      breaks.push({
        from: prev.number,
        to: next.number,
        days,
        date: next.air_date,
        possible: anime && days >= 42 && season.parts.length < 2,
      })
  }
  return breaks
}

export function remainingTime(series: SeriesDetail) {
  let left = 0,
    available = 0
  const tracking =
    series.watch?.enabled &&
    !!(series.watch.viewers?.length || series.watch.users?.length || series.watch.watched_through)
  for (const season of series.seasons) {
    if (season.number === 0) continue
    const episodes = season.episodes.filter((e) => !series.respect_monitoring || e.monitored)
    for (const e of episodes) {
      if (tracking && seenEpisode(series, season.number, e)) continue
      left++
      if (e.has_file) available++
    }
    if (season.expected && !season.disputed) {
      const through = Math.max(
        0,
        Math.min(season.expected, (series.watch?.watched_through ?? 0) - season.number * 100000),
      )
      const known = season.episodes.filter(
        (e) => e.number > through && e.number <= (season.expected ?? 0),
      ).length
      left += Math.max(0, season.expected - through - known)
    }
  }
  return { left, available, minutes: left * (series.details?.runtime ?? 0), tracking }
}
