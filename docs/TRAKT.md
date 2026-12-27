# Trakt and Kodi

If Kodi already sends what you watch to Trakt, Finalarr can read that history without a
connection to Kodi. Each connected Trakt profile appears as a viewer. Everyone with
access to this Finalarr instance can see the imported data.

1. Open **Settings → Media servers & Trakt → Connect or reconnect Trakt**.
2. [Register a Trakt application](https://developer.trakt.tv/apps/new). Trakt asks for
   a verified GitHub account first. A **Development** app is enough.
   - **Redirect URIs:** `urn:ietf:wg:oauth:2.0:oob`, exactly as written. Trakt warns
     that it is insecure and still saves it. Finalarr signs in with a device code, so
     nothing is ever sent to this address.
   - **Allowed origins:** leave empty. Only the Finalarr server talks to Trakt.
3. Enter the client ID in Finalarr over HTTPS or on localhost. New Trakt applications
   have no client secret, so leave that field empty. If your older application has
   one, you can enter it. Request a device code and enter it at the Trakt URL shown.
   Keep Finalarr open.
4. Review matched titles and missing IDs. Confirm within ten minutes. Automatic
   following is optional and also depends on the global thresholds. With it enabled,
   recent plays from before setup can start following a show on the first sync.
5. Under **Watched**, select a viewer or view all. **Trakt watchlist** separates
   titles in Sonarr from other shows. Adding a show on Trakt does not add it to Sonarr.

The background media sync reads watched shows and the show watchlist. Movies,
individual watchlisted episodes, custom lists, play counts and playback positions
are outside this import. Matching uses the TVDB series ID and Trakt season and
episode numbers. Check alternate anime numbering before enabling automatic following.
All matching Sonarr instances receive the same marks. Manual overrides take priority.
Local changes are never sent to Trakt.

Finalarr stores the app credentials and rotating tokens encrypted using the existing
secret store. The cached lists and watched marks are normal library data. Protect
the database, backups and key accordingly. If login expires, reconnect the same
profile. The last successful import survives a failed fetch. Remove the connection
in Finalarr and revoke access on Trakt to disconnect permanently.

The dashboard combines selected viewers. A complete season with no recorded viewing
is a binge candidate. Without a viewer the same section just shows complete seasons.
Series pages can open known shows in Emby, Jellyfin or Plex after sync. Their configured
base URL must be reachable from the browser. The links contain no credentials.
Hidden dashboard rows, compact mode, saved filters and episode spoiler preferences
are stored per browser.

Under **Watched**, **Progress** lists shows you have started. **Trakt watchlist**
contains shows you have saved, including titles outside Sonarr. The search box
works across both tabs. Hiding a series removes it from Progress and Continue
watching in the current browser. Restore it under **Hidden**. This changes neither
notifications nor Trakt. Spoiler protection uses all selected viewers together.
