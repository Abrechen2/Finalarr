import { fireEvent, screen } from '@testing-library/react'
import i18n from '../i18n'
import type { SeasonDetail } from '../lib/types'
import { mockFetch, renderWithProviders } from '../test/render'
import { EpisodeList } from './EpisodeList'

afterEach(() => vi.unstubAllGlobals())
beforeEach(() => i18n.changeLanguage('de'))

const season = {
  id: 9,
  number: 2,
  episodes: [{ number: 1 }, { number: 2 }, { number: 3 }],
} as unknown as SeasonDetail

const NOW = new Date('2026-11-14T00:00:00Z')

const body = {
  language: 'de',
  errors: ['media'],
  links: { tmdb: 'https://www.themoviedb.org/tv/1/season/2' },
  episodes: [
    {
      number: 1,
      title: 'Nichts als Yuimiau-Qualität',
      overview: 'Kimihiko und Nagisa erhalten einen Auftrag.',
      air_date: '2026-10-07T12:30:00Z',
      runtime: 24,
      has_file: true,
      monitored: true,
      finale: false,
      source: 'tmdb',
      fallback: false,
    },
    {
      number: 2,
      title: 'Two',
      overview: 'English text.',
      air_date: '2026-11-04T12:30:00Z',
      runtime: null,
      has_file: false,
      monitored: true,
      finale: false,
      source: 'sonarr',
      fallback: true,
    },
    {
      number: 3,
      title: '',
      overview: '',
      air_date: '2026-12-30T12:30:00Z',
      runtime: null,
      has_file: false,
      monitored: true,
      finale: true,
      source: null,
      fallback: false,
    },
  ],
}

test('stays closed and fetches nothing until opened', () => {
  const calls = mockFetch({})
  renderWithProviders(<EpisodeList season={season} now={NOW} />)
  expect(screen.getByText('Folgen im Detail (3)')).toBeInTheDocument()
  expect(calls).toHaveLength(0)
})

test('lists the episodes in the interface language with their state and a description', async () => {
  const calls = mockFetch({ 'GET /api/v1/seasons/9/episodes?lang=de': { body } })
  renderWithProviders(<EpisodeList season={season} now={NOW} />)
  fireEvent.click(screen.getByText('Folgen im Detail (3)'))
  expect(await screen.findByText('Nichts als Yuimiau-Qualität')).toBeInTheDocument()
  expect(calls[0].url).toBe('/api/v1/seasons/9/episodes?lang=de')
  expect(screen.getByText('S02E01')).toBeInTheDocument()
  expect(screen.getByText('Kimihiko und Nagisa erhalten einen Auftrag.')).toBeInTheDocument()
  expect(screen.getByText('Quelle: TMDB')).toBeInTheDocument()
  // A text that only exists in English is marked as such.
  expect(screen.getByText('nur auf Englisch verfügbar')).toBeInTheDocument()
  expect(screen.getByText('English text.')).toBeInTheDocument()
  // Nobody knows episode 3: it still shows up, as the finale that has not aired.
  expect(screen.getByText('Titel noch unbekannt')).toBeInTheDocument()
  expect(screen.getByText('Keine Beschreibung bekannt.')).toBeInTheDocument()
  expect(screen.getByText('Staffelfinale')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Auf TMDB ansehen/ })).toHaveAttribute(
    'href',
    'https://www.themoviedb.org/tv/1/season/2',
  )
  expect(
    screen.getByText('Nicht alle Quellen waren erreichbar: Quelle: Medienserver.'),
  ).toBeInTheDocument()
})

test('spoiler protection covers unseen episodes and allows individual reveals', async () => {
  localStorage.setItem('finalarr.hideSpoilers', 'true')
  try {
    mockFetch({ 'GET /api/v1/seasons/9/episodes?lang=de': { body } })
    renderWithProviders(
      <EpisodeList season={season} now={NOW} watch={{ episodes: { '2x1': [1] } }} />,
    )
    fireEvent.click(screen.getByText('Folgen im Detail (3)'))
    expect(await screen.findByText('Nichts als Yuimiau-Qualität')).toBeInTheDocument()
    expect(screen.queryByText('Two')).toBeNull()
    expect(screen.queryByTitle('Two')).toBeNull()
    expect(screen.queryByText('English text.')).toBeNull()
    fireEvent.click(screen.getAllByText('Titel und Inhalt anzeigen')[0])
    expect(screen.getByText('Two')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Wieder verbergen'))
    expect(screen.queryByText('Two')).toBeNull()
  } finally {
    localStorage.removeItem('finalarr.hideSpoilers')
  }
})
