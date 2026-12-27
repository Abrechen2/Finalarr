import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { mockFetch, renderWithProviders } from '../test/render'
import { type Finding, type LibraryCheck, LibraryPage } from './LibraryPage'

afterEach(() => vi.unstubAllGlobals())

const check: LibraryCheck = {
  instance: 'Home',
  running: false,
  finished_at: '2026-12-27T02:12:00+00:00',
  error: null,
  checked: 751,
  failed: 0,
}
const finding: Finding = {
  id: 1,
  type: 'unknown_episode',
  series_id: 4,
  title: 'Arrested Development',
  season: 4,
  items: ['S04E16.mkv', 'S04E17.mkv'],
  details: {},
  first_seen: '2026-12-27T02:12:00+00:00',
  ignored: false,
}
const library = (findings: Finding[], checks = [check]) => ({
  'GET /api/v1/library': { body: { findings, checks } },
})

test('groups findings, hints and ignored ones', async () => {
  mockFetch(
    library([
      finding,
      { ...finding, id: 2, type: 'unknown_folder', series_id: null, title: 'Komi', season: null },
      {
        ...finding,
        id: 3,
        type: 'suspect_series',
        title: 'Golden Time',
        season: null,
        items: ['runtime'],
        details: { minutes: 24, expected: 65 },
      },
      { ...finding, id: 4, type: 'suspect_series', title: 'Tearmoon', season: null },
      { ...finding, id: 5, type: 'gap', title: 'Dendrogram', season: null, items: ['S01E01'] },
      { ...finding, id: 6, title: 'The Fairly OddParents', ignored: true },
    ]),
  )
  renderWithProviders(<LibraryPage />)
  const open = await screen.findByRole('region', { name: 'Funde · 4' })
  expect(open).toHaveTextContent('Staffel 4: 2 Dateien zu Folgen, die Sonarr nicht kennt')
  expect(open).toHaveTextContent('in Sonarr gibt es keine Serie dazu')
  expect(open).toHaveTextContent('Dateien etwa 24 Minuten lang, laut Sonarr 65')
  expect(open).toHaveTextContent('Dateinamen nennen eine andere Serie')
  expect(within(open).getByRole('link', { name: 'Arrested Development' })).toHaveAttribute(
    'href',
    '/series/4',
  )
  expect(within(open).queryByRole('link', { name: 'Komi' })).not.toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Hinweise · 1' })).toHaveTextContent(
    '1 Folge fehlt und wird nicht gesucht',
  )
  expect(screen.getByText('Ignoriert · 1')).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('751 Serien')
})

test('ignores a finding and starts a check', async () => {
  const calls = mockFetch({
    ...library([finding]),
    'PATCH /api/v1/library/findings/1': { body: { ...finding, ignored: true } },
    'POST /api/v1/library/check': { status: 202, body: { queued: true } },
  })
  renderWithProviders(<LibraryPage />)
  fireEvent.click(await screen.findByRole('button', { name: 'Ignorieren: Arrested Development' }))
  await waitFor(() => {
    const patch = calls.find((c) => c.init?.method === 'PATCH')
    expect(JSON.parse(String(patch?.init?.body))).toEqual({ ignored: true })
  })
  fireEvent.click(screen.getByRole('button', { name: 'Jetzt prüfen' }))
  await waitFor(() => expect(calls.some((c) => c.init?.method === 'POST')).toBe(true))
})

test('says when a check runs, stopped or left series out', async () => {
  mockFetch(
    library(
      [],
      [
        { ...check, running: true, failed: 2 },
        { ...check, instance: 'Second', checked: null, error: 'Sonarr cannot be reached' },
      ],
    ),
  )
  renderWithProviders(<LibraryPage />)
  const status = await screen.findByText(/Home: Prüfung läuft/)
  expect(status).toBeInTheDocument()
  expect(screen.getByText(/2 Serien konnten nicht geprüft werden/)).toBeInTheDocument()
  expect(screen.getByText('Prüfung abgebrochen: Sonarr cannot be reached')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Jetzt prüfen' })).toBeDisabled()
  expect(screen.getByText('Keine offenen Funde')).toBeInTheDocument()
})

test('does not claim a clean library before the first check', async () => {
  mockFetch(library([], [{ ...check, running: true, finished_at: null, checked: null }]))
  renderWithProviders(<LibraryPage />)
  expect(await screen.findByText('Prüfung läuft')).toBeInTheDocument()
  expect(screen.queryByText('Keine offenen Funde')).not.toBeInTheDocument()
})

test('asks for Sonarr first and shows errors', async () => {
  mockFetch(library([], []))
  const { unmount } = renderWithProviders(<LibraryPage />)
  expect(await screen.findByText('Noch kein Sonarr verbunden')).toBeInTheDocument()
  unmount()
  mockFetch({ 'GET /api/v1/library': { status: 500, body: {} } })
  renderWithProviders(<LibraryPage />)
  expect(await screen.findByRole('alert')).toBeInTheDocument()
})
