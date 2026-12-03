import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import i18n from '../i18n'
import type { SeasonDetail, SeriesDetail } from '../lib/types'
import { mockFetch, renderWithProviders } from '../test/render'
import { CountSources } from './CountSources'
import { WatchCorrector } from './WatchCorrector'

afterEach(() => vi.unstubAllGlobals())
beforeEach(() => i18n.changeLanguage('de'))

const season = {
  id: 9,
  number: 1,
  state: 'airing',
  expected: null,
  have: 2,
  disputed: true,
  parts: [],
  episodes: [1, 2, 3].map((n) => ({
    id: n,
    number: n,
    absolute_number: null,
    title: `Ep ${n}`,
    air_date: '2026-10-01T15:00:00Z',
    monitored: true,
    has_file: n < 3,
    finale_type: null,
  })),
} as unknown as SeasonDetail

const series = {
  id: 5,
  watch: {
    enabled: true,
    users: [],
    episodes: { '1x1': [7] },
    viewers: [
      { id: 7, name: 'Dennis', server: 'Emby' },
      { id: 8, name: 'Anna', server: 'Emby' },
    ],
    corrected: ['1x2'],
    unwatched_on_disk: 0,
    next_unwatched: null,
  },
} as unknown as SeriesDetail

test('clicking an episode corrects its watched state for the chosen person', async () => {
  const calls = mockFetch({
    'POST /api/v1/series/5/watched': { body: { ...series.watch, corrected: [] } },
  })
  renderWithProviders(<WatchCorrector series={series} season={season} />)
  expect(screen.getByRole('button', { name: /S01E01: .*gesehen von Dennis/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /S01E02: .*manuell korrigiert/ })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /^S01E03/ }))
  fireEvent.change(screen.getByLabelText('für'), { target: { value: '8' } })
  fireEvent.click(screen.getByRole('button', { name: 'Bis hier gesehen' }))
  await waitFor(() => expect(calls).toHaveLength(1))
  expect(JSON.parse(String(calls[0].init?.body))).toEqual({
    user_id: 8,
    episodes: [
      [1, 1],
      [1, 2],
      [1, 3],
    ],
    watched: true,
  })
  await waitFor(() => expect(screen.queryByText('Bis hier gesehen')).not.toBeInTheDocument())
})

test('a corrected episode can be taken back', async () => {
  const calls = mockFetch({ 'POST /api/v1/series/5/watched': { body: series.watch } })
  renderWithProviders(<WatchCorrector series={series} season={season} />)
  fireEvent.click(screen.getByRole('button', { name: /^S01E02/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Korrektur zurücknehmen' }))
  await waitFor(() => expect(calls).toHaveLength(1))
  expect(JSON.parse(String(calls[0].init?.body))).toMatchObject({
    user_id: 7,
    episodes: [[1, 2]],
    watched: null,
  })
})

test('without a media server the grid is not clickable', () => {
  const plain = { ...series, watch: { ...series.watch, enabled: false } } as SeriesDetail
  renderWithProviders(<WatchCorrector series={plain} season={season} />)
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  expect(screen.getByLabelText(/^S01E01/)).toBeInTheDocument()
})

test('count sources explain an unclear episode count', async () => {
  mockFetch({
    'GET /api/v1/seasons/9/count-sources': {
      body: {
        expected: null,
        expected_source: null,
        disputed: true,
        state: 'airing',
        last_evaluated_at: '2026-11-14T10:00:00Z',
        sources: [
          {
            source: 'sonarr',
            count: 12,
            url: 'http://sonarr/series/x',
            detail: { listed: 14, unmonitored: 2, aired: 10, on_disk: 9, finale: null },
          },
          {
            source: 'anilist',
            count: 24,
            entries: [
              {
                id: 10,
                title: 'Part 1',
                episodes: 12,
                status: 'FINISHED',
                url: 'https://anilist.co/anime/10',
              },
              {
                id: 11,
                title: null,
                episodes: null,
                status: null,
                url: 'https://anilist.co/anime/11',
              },
            ],
            parts: [{ index: 2, from: 13, to: 24, title: 'Part 2' }],
          },
          { source: 'tvmaze', count: 25, url: 'https://www.tvmaze.com/shows/7' },
        ],
      },
    },
  })
  renderWithProviders(<CountSources seriesId={5} season={season} />)
  expect(await screen.findByText('Finalarr kennt die Folgenzahl noch nicht.')).toBeInTheDocument()
  expect(screen.getByText(/meldet es keine komplette Staffel/)).toBeInTheDocument()
  // Sonarr shows what it lists (14), and says why it counts fewer.
  const sonarr = within(screen.getByRole('heading', { name: 'Sonarr' }).closest('li')!)
  expect(sonarr.getByText('14')).toBeInTheDocument()
  expect(sonarr.getByText('Finalarr zählt davon 12.')).toBeInTheDocument()
  expect(sonarr.getByText('10 schon ausgestrahlt')).toBeInTheDocument()
  expect(sonarr.getByText('9 auf der Platte')).toBeInTheDocument()
  expect(sonarr.getByText(/2 Folgen sind in Sonarr nicht überwacht/)).toBeInTheDocument()
  // AniList: each entry says what it is, with a button to look it up there.
  const anilist = within(screen.getByRole('heading', { name: 'AniList' }).closest('li')!)
  expect(anilist.getByText('Part 1')).toBeInTheDocument()
  expect(anilist.getByText('12 Folgen · abgeschlossen')).toBeInTheDocument()
  const buttons = anilist.getAllByRole('link', { name: /Auf AniList ansehen/ })
  expect(buttons.map((b) => b.getAttribute('href'))).toEqual([
    'https://anilist.co/anime/10',
    'https://anilist.co/anime/11',
  ])
  expect(anilist.getByText('Eintrag 11')).toBeInTheDocument()
  expect(anilist.getByText('Teil 2: Folge 13–24')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Auf TVmaze ansehen/ })).toHaveAttribute(
    'href',
    'https://www.tvmaze.com/shows/7',
  )
})

test('the episode menu opens at the episode and closes with Escape or a click elsewhere', () => {
  renderWithProviders(<WatchCorrector series={series} season={season} />)
  expect(screen.getByRole('button', { name: 'Ganze Staffel gesehen' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /^S01E03/ }))
  expect(screen.getByRole('group', { name: 'S01E03 korrigieren' })).toBeInTheDocument()
  fireEvent.keyDown(document, { key: 'Escape' })
  expect(screen.queryByRole('group', { name: 'S01E03 korrigieren' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /^S01E03/ }))
  fireEvent.mouseDown(document.body)
  expect(screen.queryByRole('group', { name: 'S01E03 korrigieren' })).not.toBeInTheDocument()
})

const sourcesBody = (override: boolean) => ({
  expected: override ? 14 : null,
  expected_source: override ? 'override' : null,
  disputed: false,
  state: 'airing',
  last_evaluated_at: null,
  sources: [
    {
      source: 'sonarr',
      count: 0,
      url: 'http://sonarr/series/x',
      detail: { listed: 12, unmonitored: 12, aired: 12, on_disk: 12, finale: null },
    },
    { source: 'anilist', count: 14, url: 'https://anilist.co/anime/10', entries: [], parts: [] },
    ...(override ? [{ source: 'override', count: 14 }] : []),
  ],
})

test('a source card can be chosen as the count Finalarr goes with', async () => {
  const calls = mockFetch({
    'GET /api/v1/seasons/9/count-sources': { body: sourcesBody(false) },
    'PATCH /api/v1/seasons/9': { body: {} },
  })
  renderWithProviders(<CountSources seriesId={5} season={season} />)
  const sonarr = within((await screen.findByRole('heading', { name: 'Sonarr' })).closest('li')!)
  // Sonarr lists 12 (none monitored): that is the number the button uses.
  expect(
    sonarr.getByText('Finalarr rechnet dann mit 12 Folgen, bis du es zurücknimmst.'),
  ).toBeInTheDocument()
  fireEvent.click(sonarr.getByRole('button', { name: 'Diese Zahl verwenden' }))
  await waitFor(() => expect(calls.some((c) => c.init?.method === 'PATCH')).toBe(true))
  const patch = calls.find((c) => c.init?.method === 'PATCH')!
  expect(patch.url).toBe('/api/v1/seasons/9')
  expect(JSON.parse(String(patch.init?.body))).toEqual({ expected_override: 12 })
})

test('a chosen number can be taken back and its card is the one in use', async () => {
  const calls = mockFetch({
    'GET /api/v1/seasons/9/count-sources': { body: sourcesBody(true) },
    'PATCH /api/v1/seasons/9': { body: {} },
  })
  renderWithProviders(<CountSources seriesId={5} season={season} />)
  const mine = within(
    (await screen.findByRole('heading', { name: 'Von dir festgelegt' })).closest('li')!,
  )
  expect(mine.getByText('Hiermit rechnet Finalarr')).toBeInTheDocument()
  expect(mine.queryByRole('button', { name: 'Diese Zahl verwenden' })).not.toBeInTheDocument()
  fireEvent.click(mine.getByRole('button', { name: 'Festlegung zurücknehmen' }))
  await waitFor(() => expect(calls.some((c) => c.init?.method === 'PATCH')).toBe(true))
  expect(JSON.parse(String(calls.find((c) => c.init?.method === 'PATCH')!.init?.body))).toEqual({
    expected_override: null,
  })
})
