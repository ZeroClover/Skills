# Authentication and scopes

The wrapper turns an OAuth client (a Tailscale trust credential) into short-lived API access tokens. Each token carries the scopes and tags of its OAuth client, and only an admin can change those in the admin console under Trust credentials. When a call fails for lack of permission, the fix is a change by the user, not a different request.

## Token lifecycle

- The token endpoint is `POST https://api.tailscale.com/api/v2/oauth/token` with the client credentials grant. Tokens currently last 3600 seconds; the wrapper stores the `expires_in` the server returns.
- The cache file is `tailscale-api/token.json` under the system temp directory (`python3 -c 'import tempfile; print(tempfile.gettempdir())'`), with mode 0600 in a 0700 directory. It records the credential source and client ID, so switching between the environment variables and 1Password, or to another client ID, mints a new token.
- The wrapper mints a new token when the cached one has under 300 seconds left, when `token --refresh` is run, or after a 401 on a cached token. `token --drop` deletes the cache.
- Tailscale writes each mint to the configuration audit log with the client ID as actor, which is one reason to reuse tokens.

## Diagnosing failures

| Symptom | Meaning | Action |
|---|---|---|
| exit 2, `set both ... or neither` | only one environment variable is set | set both, or unset both to use 1Password |
| exit 2, `op read failed` or `timed out` | 1Password is locked, signed out, or the prompt was not approved | ask the user to unlock or approve 1Password, or to set the environment variables |
| exit 2, `token endpoint returned HTTP 401` | the client ID or secret is wrong, or the client was revoked | report it; the user replaces the credential |
| HTTP 401 after the automatic retry | a freshly minted token is also rejected | report that the OAuth client is rejected; the user checks or replaces it |
| HTTP 403 | the token lacks the operation's scope, or tags do not match | compare `token` output with the scope in `references/endpoints.md`, then tell the user which scope or tag the OAuth client needs |
| an invite operation fails | the operation needs a user-owned API token | report that it cannot run with an OAuth client |

`python3 "$T" token` (with `T` from `SKILL.md`) prints the granted `scope`, a space-separated list such as `all` or `devices:core:read dns:read`.

## Scope rules

- Write scopes (`dns`, `devices:core`, ...) include their `:read` counterpart. `all` grants every operation, including ones added later; `all:read` grants every read.
- Every token can `GET /tailnet/-/keys/{keyId}` for its own key.
- `devices:core`, `auth_keys`, and `all` clients carry tags. Auth keys a client creates must use exactly those tags, or tags those tags own.
- Some scopes need companions: `policy_file` needs `devices:core:read` and `devices:posture_attributes` (`policy_file:read` needs the `:read` forms); `services` needs `devices:core` for its device endpoints; creating auth keys or OAuth apps with node attributes needs `devices:posture_attributes`.
- Tailnet settings are split across scopes: `feature_settings` for most, `policy_file` for policy management, `logs:network` for network logging, `networking_settings` for HTTPS certificates.
- Clients created before November 14, 2024 may hold legacy scopes: `devices` maps to `devices:core`, `auth_keys`, and `devices:posture_attributes`; `routes` to `devices:routes`; `acl` to `policy_file`; `logs` to `logs:configuration`; `network-logs` to `logs:network`.

Operations that need a user-owned API access token, such as creating or resending user invites and creating, resending, or accepting device invites, are outside this wrapper's reach.

The scope reference is https://tailscale.com/docs/reference/trust-credentials.md.
