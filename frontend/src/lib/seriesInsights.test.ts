import { remainingTime, seasonBreaks } from './seriesInsights'
import type { SeriesDetail, SeasonDetail } from './types'

const season = {
  number: 1,
  expected: 5,
  parts: [],
  episodes: [
    { number: 1, has_file: true, air_date: '2026-01-01' },
    { number: 2, has_file: true, air_date: '2026-01-08' },
    { number: 3, has_file: false, air_date: '2026-04-02' },
  ],
} as unknown as SeasonDetail

test('long anime gaps are tentative and existing parts take precedence', () => {
  expect(seasonBreaks(season, true)).toMatchObject([{ from: 2, to: 3, days: 84, possible: true }])
  expect(seasonBreaks(season, false)[0].possible).toBe(false)
  expect(
    seasonBreaks({ ...season, parts: [{}, {}] as SeasonDetail['parts'] }, true)[0].possible,
  ).toBe(false)
  expect(
    seasonBreaks({ ...season, episodes: [season.episodes[0], season.episodes[2]] }, true),
  ).toEqual([])
})

test('runtime includes future episodes once, skips specials and respects watched marks', () => {
  const show = {
    seasons: [season, { ...season, number: 0 }],
    details: { runtime: 25 },
    watch: { enabled: true, viewers: [{}], episodes: { '1x1': [1, 2] } },
  } as unknown as SeriesDetail
  expect(remainingTime(show)).toMatchObject({ left: 4, available: 1, minutes: 100 })
  show.watch!.watched_through = 100004
  expect(remainingTime(show)).toMatchObject({ left: 1, available: 0, minutes: 25 })
})
