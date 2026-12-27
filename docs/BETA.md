# Finalarr preview

## Explore a sample library

This preview uses the normal frontend and an isolated, temporary SQLite database.
It has a set of fictional series, library check findings, a sample Trakt profile and simulated notifications.
No background sync runs. Browser preferences work and changes to server data are
blocked. Stopping the process discards the sample library.

With Python 3.12 and Node.js 22 installed, run these commands from the repository root
in a POSIX shell.

```sh
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install --require-hashes -r backend/requirements.txt
(cd frontend && npm ci && npx vite build)
PYTHONPATH=backend backend/.venv/bin/python scripts/preview.py
```

1. Open [Overview](http://127.0.0.1:15792/). Compare **Paper Moons**, a complete
   season, with **The Glass District**, which has a gap.
2. Open [Watched](http://127.0.0.1:15792/watch). Hide a show, find it under
   **Hidden**, then restore it. Check that the viewing totals stay the same.
3. Switch to [Trakt watchlist](http://127.0.0.1:15792/watch?list=trakt).
   Search for **Orbit Station** to find a show outside Sonarr.
4. Open [Library](http://127.0.0.1:15792/library) to see what the nightly check reports.
5. Turn on spoiler protection under [Appearance](http://127.0.0.1:15792/settings?tab=appearance).
   Open [Northern Signal](http://127.0.0.1:15792/series/1) and expand the episode list.
   Episodes 1–4 have titles. Reveal episode 5 on its own.

## Test a real integration

Use the [Docker setup](../README.md#install) with a separate configuration directory and a test library.
Follow the [Trakt guide](TRAKT.md). Check the preview against your history before
confirming. Leave automatic following off for the first import. Check that a second
sync preserves counts and manual corrections. Test a series with differing episode
numbering if you have one.

The automated tests use simulated Trakt responses. Large Trakt histories and media links
on your network are worth checking yourself. Keep your stable
container and its volume unchanged. To return to stable, stop the test container
and use the original installation.
