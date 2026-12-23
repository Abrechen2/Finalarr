import { seriesHighlights, seenEpisode } from './seriesHighlights'
import type { SeriesDetail } from './types'

const now = new Date('2026-03-05T00:00:00Z')
function fixture() {
  return {
    respect_monitoring: true,
    watch: { enabled: true, episodes: { '1x1': [1, 2], '0x5': [1] } },
    seasons: [
      { number: 0, episodes: [{ number: 5, has_file: true }] },
      {
        number: 1,
        episodes: [1, 2, 3, 4, 5].map((number) => ({
          number,
          has_file: number < 3 || number === 4,
          monitored: true,
          air_date: number === 5 ? '2026-03-07T12:00:00Z' : '2026-03-01T00:00:00Z',
          finale_type: number === 5 ? 'season' : null,
        })),
      },
    ],
  } as unknown as SeriesDetail
}

test('availability ends at the first gap and ignores specials', () => {
  const summary = seriesHighlights(fixture(), now)
  expect(summary.next?.code).toBe('S01E02')
  expect(summary.gap?.code).toBe('S01E03')
  expect(summary.airing?.code).toBe('S01E05')
  expect(summary.playable).toHaveLength(1)
})
test('a missing episode blocks later suggestions until ignored or watched', () => {
  const series = fixture()
  series.watch!.watched_through = 100002
  expect(seenEpisode(series, 1, series.seasons[1].episodes[1])).toBe(true)
  expect(seriesHighlights(series, now)).toMatchObject({ blocked: true, next: undefined })
  series.seasons[1].episodes[2].monitored = false
  expect(seriesHighlights(series, now).next?.code).toBe('S01E04')
  series.respect_monitoring = false
  expect(seriesHighlights(series, now).blocked).toBe(true)
  series.watch!.watched_through = 100003
  expect(seriesHighlights(series, now).next?.code).toBe('S01E04')
})
test('no account offers the first episode without claiming the viewer watched anything', () => {
  const series = fixture()
  delete series.watch
  expect(seriesHighlights(series, now)).toMatchObject({ started: false, next: { code: 'S01E01' } })
})
test('an unaired episode blocks jumping ahead without being called missing', () => {
  const series = fixture()
  series.watch!.watched_through = 100002
  series.seasons[1].episodes[2].air_date = '2026-03-06T01:00:00Z'
  expect(seriesHighlights(series, now)).toMatchObject({
    next: undefined,
    gaps: [],
    airing: { code: 'S01E03' },
  })
})
