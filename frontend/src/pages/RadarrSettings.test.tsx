import { fireEvent, screen, waitFor } from '@testing-library/react'
import { mockFetch, renderWithProviders } from '../test/render'
import { RadarrSettings } from './RadarrSettings'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const radarr = {
  id: 1,
  name: 'Films',
  url: 'http://radarr:7878',
  api_key: '***abcd',
  enabled: true,
  last_sync_at: null,
  last_error: 'Radarr cannot be reached',
  collections: 4,
  complete: 1,
}

test('row shows collections and error; sync and delete call the API', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  const calls = mockFetch({
    'GET /api/v1/radarr': { body: [radarr] },
    'POST /api/v1/radarr/1/sync': { status: 202, body: { queued: true } },
    'DELETE /api/v1/radarr/1': { status: 204, body: {} },
  })
  renderWithProviders(<RadarrSettings />)
  expect(await screen.findByText('Films')).toBeInTheDocument()
  expect(screen.getByText(/4 Sammlungen, 1 komplett/)).toBeInTheDocument()
  expect(screen.getByText('Radarr cannot be reached')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Jetzt abgleichen' }))
  fireEvent.click(screen.getByRole('button', { name: 'Löschen' }))
  await waitFor(() =>
    expect(calls.map((c) => c.init?.method)).toEqual(expect.arrayContaining(['POST', 'DELETE'])),
  )
})

test('add form tests the connection and saves', async () => {
  const calls = mockFetch({
    'GET /api/v1/radarr': { body: [] },
    'POST /api/v1/radarr/test': { body: { ok: true, version: '5.1' } },
    'POST /api/v1/radarr': { status: 201, body: radarr },
  })
  renderWithProviders(<RadarrSettings />)
  fireEvent.click(await screen.findByRole('button', { name: 'Instanz hinzufügen' }))
  fireEvent.change(screen.getByLabelText('Radarr-Adresse'), { target: { value: 'http://r:7878' } })
  fireEvent.change(screen.getByLabelText('API-Schlüssel'), { target: { value: 'key' } })
  fireEvent.click(screen.getByRole('button', { name: 'Verbindung testen' }))
  expect(await screen.findByText('Verbunden mit Radarr 5.1.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Speichern' }))
  await waitFor(() =>
    expect(
      calls.some((c) => c.init?.method === 'POST' && String(c.url).endsWith('/api/v1/radarr')),
    ).toBe(true),
  )
})
