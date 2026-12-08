# Twitch EventSub setup

Twitch integration is optional and disabled by default. The backend uses EventSub WebSockets for channel chat messages and new non-gift subscriptions.

1. Register a Twitch application and obtain its client ID.
2. Obtain a user OAuth access token for the broadcaster account with the EventSub scopes required for chat reading and subscription events (`user:read:chat` and `channel:read:subscriptions`). The token must be authorized for the broadcaster/channel being monitored.
3. Configure `twitch_enabled`, `twitch_client_id`, `twitch_broadcaster_user_id`, and `twitch_bot_user_id` in the backend's effective `config/settings.json`. This adapter currently uses one broadcaster OAuth grant for both EventSub subscriptions, so set both numeric user IDs to the broadcaster's ID.
4. Set the token only in the backend process environment. In PowerShell, for the current terminal:

   ```powershell
   $env:MLC_TWITCH_ACCESS_TOKEN = "<your user access token>"
   .venv\Scripts\mlc-backend run
   ```

   Do not put the token in `settings.json`, the Fabric config, logs, source control, or a chat message. Restart the backend after rotating or replacing the token.
5. Start Minecraft with the Fabric mod and ensure `target_player` names an online player. Twitch commands route through the same bounded queue, rules, deduplication, cooldown, pairing-token WebSocket, and action acknowledgement path as YouTube events.

The adapter logs connection state and HTTP status categories without logging OAuth credentials. Missing settings or a missing environment token leaves the adapter unauthorized while other backend services can still run. Ordinary YouTube subscriber notifications are not part of this adapter.
