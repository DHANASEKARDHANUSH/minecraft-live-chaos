# YouTube setup

The YouTube Data API v3 adapter is opt-in (`youtube_enabled: false` by default) and uses the official OAuth read-only flow.

1. Create a Google Cloud project and enable **YouTube Data API v3**.
2. Configure the OAuth consent screen. For a testing app, add the channel owner as a test user. Google may require verification before broad user distribution.
3. Create an OAuth client ID of type **Desktop app** and download its JSON file.
4. Store it privately at `backend/.secrets/youtube-oauth-client.json` for a source checkout, or in the `.secrets/` subdirectory of the OS-specific backend data directory for a wheel install. `.secrets/` is ignored by Git.
5. From `backend/`, install the project and run `mlc-backend youtube-auth`. OAuth grants are stored in the OS keyring; the adapter refuses to use a plaintext keyring backend.
6. Set `youtube_enabled` to `true` in `backend/config/settings.json`. If the account controls multiple channels, set `youtube_channel_id` explicitly.
7. Start a livestream with enabled live chat and run `mlc-backend run`.

Run `mlc-backend youtube-revoke` to revoke the grant. Tokens are not returned through the local API or written to logs. Never commit the client JSON or keyring export.

The implementation uses `liveChatMessages.streamList`, preserves message IDs for deduplication, handles page tokens and reconnects, and respects configured quota pacing. It processes the live chat event types listed in [backend README](../backend/README.md). It does not create subscriber events for ordinary free subscriptions.

Tests mock Google responses and do not verify credentials or a real broadcast. A live authorized-channel smoke test remains on the release checklist.
