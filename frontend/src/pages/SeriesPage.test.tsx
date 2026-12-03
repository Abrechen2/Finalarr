import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router'
import type { SeriesDetail, SeriesSummary } from '../lib/types'
import { mockFetch, renderWithProviders } from '../test/render'
import { SeriesDetailPage } from './SeriesDetailPage'
import { SeriesPage } from './SeriesPage'

afterEach(() => vi.unstubAllGlobals())

const slime: SeriesSummary = {
  id: 1,
  instance_id: 1,
  title: 'Slime',
  year: 2018,
  series_type: 'anime',
  status: 'continuing',
  poster_url: null,
  monitored: true,
  followed: true,
  include_specials: false,
  respect_monitoring: true,
  calendar: true,
  anilist_id: null,
  anilist_resolution: 'none',
  tags: [],
  seasons: [{ id: 3, number: 3, state: 'airing', expected: 24, have: 7, disputed: false }],
}
const andor: SeriesSummary = {
  ...slime,
  id: 2,
  title: 'Andor',
  series_type: 'standard',
  followed: false,
  seasons: [],
}

test('lists series with progress for followed ones', async () => {
  mockFetch({ 'GET /api/v1/series': { body: { items: [andor, slime], next_cursor: null } } })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  const rows = await screen.findAllByRole('listitem')
  expect(within(rows[0]).getByText('Andor')).toBeInTheDocument()
  expect(within(rows[1]).getByText('7/24')).toBeInTheDocument()
  expect(within(rows[1]).getByText('2018 · Anime')).toBeInTheDocument()
})

test('filters go into the request', async () => {
  const calls = mockFetch({
    'GET /api/v1/series': { body: { items: [andor, slime], next_cursor: null } },
    'GET /api/v1/series?followed=true': { body: { items: [slime], next_cursor: null } },
  })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  await screen.findByText('Andor')
  fireEvent.click(screen.getByRole('button', { name: 'Gefolgt' }))
  await waitFor(() => expect(screen.queryByText('Andor')).not.toBeInTheDocument())
  expect(calls.map((c) => c.url)).toContain('/api/v1/series?followed=true')
})

test('follow toggle patches the series', async () => {
  const calls = mockFetch({
    'GET /api/v1/series': { body: { items: [andor], next_cursor: null } },
    'PATCH /api/v1/series/2': { body: { ...andor, followed: true, sonarr_url: 'x', seasons: [] } },
  })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  fireEvent.click(await screen.findByRole('button', { name: 'Folgen' }))
  await waitFor(() => expect(calls.some((c) => c.init?.method === 'PATCH')).toBe(true))
  const patch = calls.find((c) => c.init?.method === 'PATCH')
  expect(JSON.parse(String(patch?.init?.body))).toEqual({ followed: true })
})

test('load more fetches the next page', async () => {
  mockFetch({
    'GET /api/v1/series': { body: { items: [andor], next_cursor: 'abc' } },
    'GET /api/v1/series?cursor=abc': { body: { items: [slime], next_cursor: null } },
  })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  fireEvent.click(await screen.findByRole('button', { name: 'Mehr laden' }))
  expect(await screen.findByText('Slime')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Mehr laden' })).not.toBeInTheDocument()
})

test('follow all monitored reports how many were added', async () => {
  mockFetch({
    'GET /api/v1/series': { body: { items: [], next_cursor: null } },
    'POST /api/v1/series/follow-monitored': { body: { followed: 12 } },
  })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  expect(await screen.findByText('Keine Serien')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Allen folgen' }))
  expect(await screen.findByRole('status')).toHaveTextContent('12 Serien neu gefolgt')
})

test('an empty filter result says so', async () => {
  mockFetch({ 'GET /api/v1/series?q=zz': { body: { items: [], next_cursor: null } } })
  renderWithProviders(<SeriesPage />, { route: '/series?q=zz' })
  expect(await screen.findByText('Keine Serie passt zu diesem Filter.')).toBeInTheDocument()
})

test('list errors are shown', async () => {
  mockFetch({ 'GET /api/v1/series': { status: 500, body: { error: { code: 'x', message: 'y' } } } })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  expect(await screen.findByRole('alert')).toHaveTextContent('Etwas ist schiefgelaufen')
})

const detail: SeriesDetail = {
  ...slime,
  sonarr_url: 'http://sonarr:8989/series/slime',
  seasons: [
    {
      id: 3,
      number: 3,
      state: 'aired',
      expected: 24,
      have: 1,
      disputed: true,
      expected_source: 'anilist',
      expected_override: null,
      anilist_count: 24,
      parts_mode: 'season',
      anilist_ids: [],
      anilist_pinned: false,
      anilist_start: null,
      monitored: true,
      state_since: null,
      parts: [],
      episodes: [
        {
          id: 1,
          number: 1,
          absolute_number: null,
          title: 'E1',
          air_date: '2024-01-01T00:00:00Z',
          monitored: true,
          has_file: true,
          finale_type: null,
        },
      ],
    },
    {
      ...{ id: 4, number: 4, state: 'unknown', expected: null, have: 0, disputed: false },
      expected_source: null,
      expected_override: null,
      anilist_count: null,
      parts_mode: 'season',
      anilist_ids: [],
      anilist_pinned: false,
      anilist_start: null,
      monitored: true,
      state_since: null,
      parts: [],
      episodes: [],
    },
  ],
}

function renderDetail() {
  renderWithProviders(
    <Routes>
      <Route path="/series/:id" element={<SeriesDetailPage />} />
    </Routes>,
    { route: '/series/1' },
  )
}

test('detail shows seasons, dispute, unknown season hint and the Sonarr link', async () => {
  mockFetch({ 'GET /api/v1/series/1': { body: detail } })
  renderDetail()
  expect(await screen.findByRole('heading', { name: 'Slime' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'In Sonarr öffnen' })).toHaveAttribute(
    'href',
    detail.sonarr_url,
  )
  expect(screen.getByText('24 Folgen erwartet (Quelle: AniList)')).toBeInTheDocument()
  expect(screen.getByRole('note')).toHaveTextContent('Sonarr listet 1 Folgen, AniList nennt 24')
  expect(screen.getByText('Sonarr kennt diese Staffel noch nicht.')).toBeInTheDocument()
  const headings = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
  expect(headings).toEqual(['News', 'Staffel 4', 'Staffel 3'])
})

test('detail of an unfollowed series explains why nothing happens', async () => {
  mockFetch({ 'GET /api/v1/series/1': { body: { ...detail, followed: false } } })
  renderDetail()
  expect(await screen.findByRole('button', { name: 'Folgen' })).toBeInTheDocument()
  expect(screen.getAllByText(/Du folgst dieser Serie nicht/)[0]).toBeInTheDocument()
})

test('detail 404 shows an error', async () => {
  mockFetch({
    'GET /api/v1/series/1': { status: 404, body: { error: { code: 'not_found', message: 'x' } } },
  })
  renderDetail()
  expect(await screen.findByRole('alert')).toBeInTheDocument()
})

test('follow all with a Sonarr tag', async () => {
  const calls = mockFetch({
    'GET /api/v1/series': { body: { items: [], next_cursor: null } },
    'GET /api/v1/series/tags': { body: ['anime', 'kids'] },
    'POST /api/v1/series/follow-monitored': { body: { followed: 3 } },
  })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  fireEvent.change(await screen.findByLabelText('Sonarr-Tag'), { target: { value: 'anime' } })
  fireEvent.click(screen.getByRole('button', { name: 'Alle mit Tag folgen' }))
  expect(await screen.findByRole('status')).toHaveTextContent('3 Serien neu gefolgt')
  const post = calls.find((c) => c.init?.method === 'POST')
  expect(JSON.parse(String(post?.init?.body))).toEqual({ tag: 'anime', include_unmonitored: true })
})

test('watch and follow-mode filters and badges', async () => {
  const watched = {
    ...slime,
    follow_mode: 'auto' as const,
    watched: 5,
    watch_state: 'unknown' as const,
  }
  const calls = mockFetch({
    'GET /api/v1/series': { body: { items: [andor, watched], next_cursor: null } },
    'GET /api/v1/series?watch=behind': { body: { items: [watched], next_cursor: null } },
    'GET /api/v1/series?watch=behind&follow=auto': {
      body: { items: [watched], next_cursor: null },
    },
  })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  expect(await screen.findByText('5 gesehen')).toBeInTheDocument()
  expect(screen.getByText('automatisch')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Gesehen: alle'), { target: { value: 'behind' } })
  fireEvent.change(screen.getByLabelText('Folgen: alle'), { target: { value: 'auto' } })
  await waitFor(() =>
    expect(calls.map((c) => c.url)).toContain('/api/v1/series?watch=behind&follow=auto'),
  )
})

test('the season count and the episode list stay closed until asked for', async () => {
  mockFetch({ 'GET /api/v1/series/1': { body: detail } })
  renderDetail()
  await screen.findByRole('heading', { name: 'Slime' })
  expect(screen.queryByRole('button', { name: /Einstellungen für/ })).not.toBeInTheDocument()
  // Even the disputed season 3 and the season 4 without a count start closed.
  const count = screen.getByRole('button', { name: /^Staffel 3: 1 von 24 Folgen/ })
  expect(count).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByLabelText('Folgenzahl selbst festlegen')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Jetzt prüfen' })).not.toBeInTheDocument()
  fireEvent.click(count)
  expect(count).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getAllByLabelText('Folgenzahl selbst festlegen')).toHaveLength(1)
  expect(screen.getByRole('button', { name: 'Jetzt prüfen' })).toBeInTheDocument()
})

test('a live-action dispute names the external source', async () => {
  const live = {
    ...detail,
    series_type: 'standard' as const,
    seasons: detail.seasons.map((s) =>
      s.disputed
        ? { ...s, anilist_count: null, external_count: 10, external_source: 'tvmaze' as const }
        : s,
    ),
  }
  mockFetch({ 'GET /api/v1/series/1': { body: live } })
  renderDetail()
  expect(await screen.findByRole('note')).toHaveTextContent(
    'Sonarr listet 1 Folgen, TVmaze nennt 10',
  )
})

test('back from a series returns to the same list position and filters', async () => {
  const scrollTo = vi.fn()
  vi.stubGlobal('scrollTo', scrollTo)
  mockFetch({
    'GET /api/v1/series?followed=true': { body: { items: [andor, slime], next_cursor: null } },
    'GET /api/v1/series/1': { body: detail },
  })
  renderWithProviders(
    <Routes>
      <Route path="/series" element={<SeriesPage />} />
      <Route path="/series/:id" element={<SeriesDetailPage />} />
    </Routes>,
    { route: '/series?followed=true' },
  )
  Object.defineProperty(window, 'scrollY', { value: 840, configurable: true })
  fireEvent.click(await screen.findByRole('link', { name: 'Slime' }))
  expect(scrollTo).toHaveBeenLastCalledWith(0, 0) // the series page opens at the top
  const back = await screen.findByRole('link', { name: /Zurück/ })
  expect(back).toHaveAttribute('href', '/series?followed=true')
  fireEvent.click(back)
  await screen.findByRole('link', { name: 'Slime' })
  await waitFor(() => expect(scrollTo).toHaveBeenLastCalledWith(0, 840))
})

test('a card shows what comes next and how far it was watched, on one title line', async () => {
  const long = {
    ...slime,
    title: 'The Aristocrat’s Otherworldly Adventure: Serving Gods Who Go Too Far',
    waiting: { key: 'announced' as const, season: 4, first_air: '2027-04-03T00:00:00Z' },
    watch_state: 'finished' as const,
    unwatched: 0,
  }
  const behind = {
    ...andor,
    followed: true,
    waiting: { key: 'airing' as const, season: 2, have: 7, expected: 12 },
    watch_state: 'behind' as const,
    unwatched: 3,
  }
  mockFetch({ 'GET /api/v1/series': { body: { items: [behind, long], next_cursor: null } } })
  renderWithProviders(<SeriesPage />, { route: '/series' })
  const title = await screen.findByRole('link', { name: long.title })
  expect(title).toHaveClass('truncate')
  expect(title).toHaveAttribute('title', long.title)
  expect(screen.getByText('Staffel 4 ab 03.04.2027')).toBeInTheDocument()
  expect(screen.getByText('Komplett gesehen')).toBeInTheDocument()
  expect(screen.getByText('Läuft · 7/12')).toBeInTheDocument()
  expect(screen.getByText('3 ungesehen')).toBeInTheDocument()
})

test('the per-series specials switch is hidden while specials are off globally', async () => {
  mockFetch({
    'GET /api/v1/series/1': { body: detail },
    'GET /api/v1/settings': { body: { specials_enabled: false } },
  })
  renderDetail()
  await screen.findByRole('heading', { name: 'Slime' })
  expect(await screen.findByLabelText('Nicht überwachte Folgen ignorieren')).toBeInTheDocument()
  await waitFor(() =>
    expect(screen.queryByLabelText('Specials (Staffel 0) einbeziehen')).not.toBeInTheDocument(),
  )
})
