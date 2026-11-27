# Recipes

Request shapes for frequent tasks, checked against the live OpenAPI spec. `T` and `SPEC` are the two scripts named in `SKILL.md`. Bodies replace whole values where noted; for anything not here, run `uv run "$SPEC" show METHOD PATH`. "What needs the user's go-ahead" in `SKILL.md` applies to each change.

## Find devices

```bash
python3 "$T" request GET /tailnet/-/devices | jq -r '.devices[] | [.nodeId, .hostname, .name, .addresses[0], .lastSeen] | @tsv'
python3 "$T" request GET /tailnet/-/devices -q hostname=web1          # exact match
python3 "$T" request GET /tailnet/-/devices -q tags=tag:prod -q tags=tag:db   # devices with both tags
python3 "$T" request GET /device/NODE_ID -q fields=all
```

`name` is the device's MagicDNS name and `hostname` its machine name in the admin console. `connectedToControl` and `lastSeen` show whether it is online.

## Subnet routes and exit nodes

A device advertises routes itself; the API only enables them. An exit node advertises `0.0.0.0/0` and `::/0`.

```bash
python3 "$T" request GET /device/NODE_ID/routes      # advertisedRoutes, enabledRoutes
python3 "$T" request POST /device/NODE_ID/routes -d '{"routes":["10.0.0.0/24","0.0.0.0/0","::/0"]}'
```

The POST replaces the enabled list: send every route that should stay enabled, usually the current `enabledRoutes` plus the additions.

## Device properties

```bash
python3 "$T" request POST /device/NODE_ID/authorized -d '{"authorized":true}'
python3 "$T" request POST /device/NODE_ID/tags -d '{"tags":["tag:server"]}'   # replaces all tags
python3 "$T" request POST /device/NODE_ID/name -d '{"name":"web1"}'
python3 "$T" request POST /device/NODE_ID/key -d '{"keyExpiryDisabled":true}'
python3 "$T" request POST /device/NODE_ID/ip -d '{"ipv4":"100.64.0.10"}'
```

Each tag must be defined, with its owners, in the policy file's `tagOwners`.

## Auth keys for new devices

```bash
python3 "$T" request POST /tailnet/-/keys -d '{
  "capabilities": {"devices": {"create": {
    "reusable": false, "ephemeral": true, "preauthorized": true, "tags": ["tag:ci"]}}},
  "expirySeconds": 3600,
  "description": "ci runner"
}'
```

- Keys created with an OAuth token belong to the tailnet and require `tags` matching the OAuth client's tags or tags they own.
- `expirySeconds` defaults to 90 days; give short-lived keys an explicit value.
- The response's `key` field is shown only once. Deliver it to the destination the user chose, such as a secret store or an environment file, rather than into the conversation.
- `GET /tailnet/-/keys` lists keys (`-q all=true` for every type); `DELETE /tailnet/-/keys/KEY_ID` revokes one.

## DNS

```bash
python3 "$T" request GET /tailnet/-/dns/configuration
python3 "$T" request POST /tailnet/-/dns/nameservers -d '{"dns":["1.1.1.1","8.8.8.8"]}'     # replaces the list
python3 "$T" request POST /tailnet/-/dns/searchpaths -d '{"searchPaths":["corp.example.com"]}'  # replaces the list
python3 "$T" request POST /tailnet/-/dns/preferences -d '{"magicDNS":true}'
python3 "$T" request PATCH /tailnet/-/dns/split-dns -d '{"corp.example.com":["10.0.0.53"],"old.example.com":null}'
```

`PATCH` on split DNS changes only the listed domains, and `null` removes a domain's nameservers. `PUT` replaces the entire split DNS map.

## Users

```bash
python3 "$T" request GET /tailnet/-/users | jq -r '.users[] | [.id, .loginName, .role, .status] | @tsv'
```

Role, approval, suspension, restoration, and deletion use `POST /users/USER_ID/{role,approve,suspend,restore,delete}`. The role body is `{"role":"member"}`, with `owner`, `admin`, `it-admin`, `network-admin`, `billing-admin`, and `auditor` as other values. Check the other bodies with `uv run "$SPEC" show`.
