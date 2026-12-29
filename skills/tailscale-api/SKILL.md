---
name: tailscale-api
description: Read and change tailnet state through the Tailscale control-plane API (devices, routes, tags, auth keys, policy file, DNS, users, webhooks, services, settings, logs) with a wrapper that mints and caches OAuth access tokens. Use when a task needs data or changes from the Tailscale admin API. For the local tailscale CLI on this machine (tailscale up, status, serve, ssh), use the CLI instead.
---

# Tailscale API

Send every Tailscale API call through `scripts/tailscale_api.py`. It authenticates with an OAuth client, caches the access token on disk, and mints a new one only when the cached token has under five minutes left, so repeated calls reuse one token and the client secret never enters a command line. It uses the system `python3` and the standard library only.

## Credentials

The wrapper reads `TAILSCALE_OAUTH_CLIENT_ID` and `TAILSCALE_OAUTH_CLIENT_SECRET`. When both are unset, it runs `op read` on `op://CI/Tailscale OAuth Credentials/Client ID` and `op://CI/Tailscale OAuth Credentials/Client secret`. It reads credentials only while minting. Use the configured 1Password service account for unattended runs.

Never print, log, or write the client secret or an access token; `token` reports scope and expiry without them. If the wrapper exits 2 with a credential error, check `references/auth-and-scopes.md`. If access is still blocked, report the specific missing access without requesting credentials in chat.

## Making requests

`T` is `scripts/tailscale_api.py` and `SPEC` is `scripts/tailscale_spec.py`, both in this skill's directory; set both to their absolute paths or invoke the absolute paths directly.

```bash
python3 "$T" request GET /tailnet/-/devices
python3 "$T" request GET /tailnet/-/devices -q fields=all -q tags=tag:server
python3 "$T" request POST /device/NODE_ID/routes -d '{"routes":["10.0.0.0/24"]}'
python3 "$T" request POST /tailnet/-/acl --data-file "$WORK/policy.hujson" \
  -H 'Content-Type: application/hujson' -H 'If-Match: "ETAG"'
python3 "$T" token            # granted scope, expiry, cached or minted
```

- Paths are relative to `https://api.tailscale.com/api/v2`; the wrapper sends requests to that host only.
- `-d` takes a body string and `--data-file` a file or `-` for stdin. A body is sent as JSON and checked before sending unless you set `Content-Type`.
- stdout carries the response body, with JSON pretty-printed, so it pipes into `jq`. stderr carries `tailscale-api:` status lines; `--show-headers` adds the status line and response headers there.
- Exit 0 means HTTP 2xx. Exit 1 means HTTP 400 or above, with the error body on stdout. Exit 2 means a usage, credential, or network failure, explained on stderr. After exit 2 on a state-changing request, read the state back before resending it, because the server may have applied it.
- A 401 on a cached token triggers one new token and one retry automatically.

## Request conventions

- Use `-` for `{tailnet}`: it means the token's own tailnet.
- Identify devices by `nodeId` from the device list; the numeric `id` also works.
- Device lists return a default field set; add `-q fields=all` for routes, posture, and connectivity. Filters such as `-q hostname=web1` match exactly and combine with AND.
- Endpoints that set routes, tags, DNS nameservers, search paths, split DNS (PUT), DNS configuration, or the policy file replace the whole value. Read the current value, change it, and send the complete result. `PATCH /dns/split-dns` changes only the domains it names.
- Results arrive in one response; there is no pagination. Errors carry `{"message": "..."}`.

## What needs the user's go-ahead

Reads run without asking, including `POST /acl/validate` and `POST /acl/preview`, which change nothing. A change runs when the user's request covers it: "approve the subnet routes on web1" covers setting those routes on that device.

Before the following requests, show the user the exact method, path, and body and wait for approval, because each one can cut devices or people off the tailnet or create a secret, and the API has no undo:

- any DELETE, expiring a device key, and revoking a device's authorization
- replacing the policy file or the DNS configuration, and changing tailnet settings
- changing a user's role, or suspending, restoring, or deleting a user
- creating an auth key, OAuth client, federated identity, OAuth app, webhook, or tailnet, and rotating a webhook secret. The response shows the key or secret once, so ask the user where it should go before creating it.
- any change wider than the request, such as one touching devices or settings the user did not name

## Finding the endpoint and its body

1. Check `references/recipes.md` for common tasks and `references/endpoints.md` for the operation and its required scope.
2. For operations not covered by `references/recipes.md`, when parameters are ambiguous, or after an HTTP 400 schema error, query the OpenAPI spec (cached locally for 1 hour; pass `--refresh` to force a reload):
   ```bash
   uv run "$SPEC" show POST /tailnet/-/keys
   uv run "$SPEC" list routes
   ```
   The spec is authoritative where it differs from the index or recipes.

## Verify changes

Check the affected resource against the requested outcome, including unrelated entries that a replacement must preserve. Use a read-back where supported. If the API only acknowledges a request, distinguish acceptance from a verified state change. After an ambiguous failure, stop before retrying if you cannot tell whether the write took effect.

For one-time secrets, arrange direct delivery to the approved destination before sending the request. Verify delivery without displaying the value. If delivery fails, report the resource identifier when available and ask before creating another secret.

## Files

| File | Read when |
|------|-----------|
| `references/endpoints.md` | finding an operation and the OAuth scope it needs |
| `references/auth-and-scopes.md` | a 401 or 403, a credential or token error, or checking what the OAuth client may do |
| `references/policy-file.md` | reading, validating, testing, or changing the policy file (ACLs, grants, tags, tests) |
| `references/recipes.md` | common device, route, tag, auth key, and DNS tasks |
| `scripts/tailscale_api.py` | every API call (`request`, `token`) |
| `scripts/tailscale_spec.py` | parameters, request bodies, and responses from the cached/live OpenAPI spec (`list`, `show`, `--refresh`; runs with `uv run`) |
