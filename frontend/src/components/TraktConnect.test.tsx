import { fireEvent, screen } from '@testing-library/react'
import i18n from '../i18n'
import { mockFetch, renderWithProviders } from '../test/render'
import { TraktConnect } from './TraktConnect'

afterEach(() => vi.unstubAllGlobals())
beforeEach(() => i18n.changeLanguage('de'))

test('a new Trakt app connects with its client ID alone', async () => {
  const calls = mockFetch({
    'POST /api/v1/media-servers/trakt/device': {
      body: {
        ticket: 't',
        user_code: 'ABCD',
        url: 'https://auth.trakt.tv/activate',
        interval: 60,
        expires: Date.now() / 1000 + 600,
      },
    },
  })
  renderWithProviders(<TraktConnect />)
  expect(screen.getByText('urn:ietf:wg:oauth:2.0:oob')).toBeInTheDocument()
  const id = screen.getByLabelText('Client ID')
  expect(id).toBeRequired()
  expect(screen.getByLabelText(/Client Secret/)).not.toBeRequired()
  fireEvent.change(id, { target: { value: 'my-app' } })
  fireEvent.submit(id.closest('form')!)
  expect(await screen.findByText('ABCD')).toBeInTheDocument()
  expect(JSON.parse(String(calls[0].init?.body))).toEqual({
    client_id: 'my-app',
    client_secret: '',
  })
})
