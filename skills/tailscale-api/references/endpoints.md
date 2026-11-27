# Endpoint index

Every operation in the Tailscale API, grouped by area, with the OAuth scope a token needs. Paths are relative to `https://api.tailscale.com/api/v2`; pass them to the wrapper as written, with `-` for `{tailnet}` and a device's `nodeId` for `{deviceId}`.

This index is a snapshot of the live OpenAPI spec; `T` and `SPEC` are the two scripts named in `SKILL.md`. For parameters, request bodies, and responses, run `uv run "$SPEC" show METHOD PATH`; run `uv run "$SPEC" list TEXT` when an operation is missing here, because the live spec is authoritative. A token with the `all` scope can call every operation that accepts OAuth tokens, and `all:read` every such read; rows marked "user-owned API token only" need a personal token.

## Devices

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/devices` | List tailnet devices | `devices:core:read` |
| `PATCH /tailnet/{tailnet}/device-attributes` | Batch update custom device posture attributes | `devices:posture_attributes` |
| `GET /device/{deviceId}` | Get a device | `devices:core:read` |
| `DELETE /device/{deviceId}` | Delete a device | `devices:core` |
| `POST /device/{deviceId}/expire` | Expire a device's key | `devices:core` |
| `GET /device/{deviceId}/routes` | List device routes | `devices:routes:read` |
| `POST /device/{deviceId}/routes` | Set device routes | `devices:routes` |
| `POST /device/{deviceId}/authorized` | Authorize device | `devices:core` |
| `POST /device/{deviceId}/name` | Set device name | `devices:core` |
| `POST /device/{deviceId}/tags` | Set device tags | `devices:core` |
| `POST /device/{deviceId}/key` | Update device key | `devices:core` |
| `POST /device/{deviceId}/ip` | Set device IPv4 address | `devices:core` |
| `GET /device/{deviceId}/attributes` | Get device posture attributes | `devices:posture_attributes:read` |
| `POST /device/{deviceId}/attributes/{attributeKey}` | Set custom device posture attributes | `devices:posture_attributes` |
| `DELETE /device/{deviceId}/attributes/{attributeKey}` | Delete custom device posture attributes | `devices:posture_attributes` |

## PolicyFile

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/acl` | Get policy file | `policy_file:read` |
| `POST /tailnet/{tailnet}/acl` | Set policy file | `policy_file` |
| `POST /tailnet/{tailnet}/acl/preview` | Preview rule matches | `policy_file:read` |
| `POST /tailnet/{tailnet}/acl/validate` | Validate and test policy file | `policy_file:read` |

## Keys

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/keys` | List tailnet keys | `auth_keys:read`, `api_access_tokens:read`, `oauth_keys:read`, or `federated_keys:read`, per key type |
| `POST /tailnet/{tailnet}/keys` | Create an auth key or trust credential | `auth_keys` (auth keys; plus `devices:posture_attributes` with `nodeAttributes`), `oauth_keys` (OAuth clients), `federated_keys` (federated identities) |
| `GET /tailnet/{tailnet}/keys/{keyId}` | Get key | the `:read` scope for that key type; any scope for the calling key itself |
| `PUT /tailnet/{tailnet}/keys/{keyId}` | Set key | `oauth_keys` or `federated_keys` |
| `DELETE /tailnet/{tailnet}/keys/{keyId}` | Delete key | the write scope for that key type |

## DNS

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/dns/nameservers` | List DNS nameservers | `dns:read` |
| `POST /tailnet/{tailnet}/dns/nameservers` | Set DNS nameservers | `dns` |
| `GET /tailnet/{tailnet}/dns/preferences` | Get DNS preferences | `dns:read` |
| `POST /tailnet/{tailnet}/dns/preferences` | Set DNS preferences | `dns` |
| `GET /tailnet/{tailnet}/dns/searchpaths` | List DNS search paths | `dns:read` |
| `POST /tailnet/{tailnet}/dns/searchpaths` | Set DNS search paths | `dns` |
| `GET /tailnet/{tailnet}/dns/split-dns` | Get split DNS | `dns:read` |
| `PUT /tailnet/{tailnet}/dns/split-dns` | Set split DNS | `dns` |
| `PATCH /tailnet/{tailnet}/dns/split-dns` | Update split DNS | `dns` |
| `GET /tailnet/{tailnet}/dns/configuration` | Get DNS configuration | not in the scope reference; `dns:read` by area |
| `POST /tailnet/{tailnet}/dns/configuration` | Set DNS configuration | not in the scope reference; `dns` by area |

## Logging

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/logging/configuration` | List configuration audit logs | `logs:configuration:read` |
| `GET /tailnet/{tailnet}/logging/network` | List network flow logs | `logs:network:read` |
| `GET /tailnet/{tailnet}/logging/{logType}/stream/status` | Get log streaming status | `log_streaming:read` |
| `GET /tailnet/{tailnet}/logging/{logType}/stream` | Get log streaming configuration | `log_streaming:read` |
| `PUT /tailnet/{tailnet}/logging/{logType}/stream` | Set log streaming configuration | `log_streaming`; plus `device_invites` and `policy_file` for a private endpoint |
| `DELETE /tailnet/{tailnet}/logging/{logType}/stream` | Disable log streaming | `log_streaming` |
| `POST /tailnet/{tailnet}/aws-external-id` | Create or get AWS external id | `log_streaming` |
| `POST /tailnet/{tailnet}/aws-external-id/{id}/validate-aws-trust-policy` | Validate external ID integration with IAM role trust policy | `log_streaming` |

## Users

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/users` | List users | `users:read` |
| `GET /users/{userId}` | Get a user | `users:read` |
| `POST /users/{userId}/role` | Update user role | `users` |
| `POST /users/{userId}/approve` | Approve a user | `users` |
| `POST /users/{userId}/suspend` | Suspend a user | `users` |
| `POST /users/{userId}/restore` | Restore a user | `users` |
| `POST /users/{userId}/delete` | Delete a user | `users` |

## UserInvites

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/user-invites` | List user invites | not in the scope reference |
| `POST /tailnet/{tailnet}/user-invites` | Create user invites | user-owned API token only; unavailable to this wrapper |
| `GET /user-invites/{userInviteId}` | Get a user invite | not in the scope reference |
| `DELETE /user-invites/{userInviteId}` | Delete a user invite | user-owned API token only; unavailable to this wrapper |
| `POST /user-invites/{userInviteId}/resend` | Resend a user invite | user-owned API token only; unavailable to this wrapper |

## DeviceInvites

| Operation | Summary | Scope |
|---|---|---|
| `GET /device/{deviceId}/device-invites` | List device invites | `device_invites:read` |
| `POST /device/{deviceId}/device-invites` | Create device invites | user-owned API token only; unavailable to this wrapper |
| `GET /device-invites/{deviceInviteId}` | Get a device invite | `device_invites:read` |
| `DELETE /device-invites/{deviceInviteId}` | Delete a device invite | `device_invites` |
| `POST /device-invites/{deviceInviteId}/resend` | Resend a device invite | user-owned API token only; unavailable to this wrapper |
| `POST /device-invites/-/accept` | Accept a device invite | user-owned API token only; unavailable to this wrapper |

## DevicePosture

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/posture/integrations` | List all posture integrations | `feature_settings:read` |
| `POST /tailnet/{tailnet}/posture/integrations` | Create a posture integration | `feature_settings` |
| `GET /posture/integrations/{id}` | Get a posture integration | `feature_settings:read` |
| `PATCH /posture/integrations/{id}` | Update a posture integration | `feature_settings` |
| `DELETE /posture/integrations/{id}` | Delete a posture integration | `feature_settings` |

## Contacts

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/contacts` | Get contacts | `account_settings:read` |
| `PATCH /tailnet/{tailnet}/contacts/{contactType}` | Update contact | `account_settings` |
| `POST /tailnet/{tailnet}/contacts/{contactType}/resend-verification-email` | Resend verification email | `account_settings` |

## Webhooks

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/webhooks` | List webhooks | `webhooks:read` |
| `POST /tailnet/{tailnet}/webhooks` | Create a webhook | `webhooks` |
| `GET /webhooks/{endpointId}` | Get webhook | `webhooks:read` |
| `PATCH /webhooks/{endpointId}` | Update webhook | `webhooks` |
| `DELETE /webhooks/{endpointId}` | Delete webhook | `webhooks` |
| `POST /webhooks/{endpointId}/test` | Test a webhook | `webhooks` |
| `POST /webhooks/{endpointId}/rotate` | Rotate webhook secret | `webhooks` |

## TailnetSettings

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/settings` | Get tailnet settings | `feature_settings:read`; `policy_file:read`, `logs:network:read`, `networking_settings:read` for their settings |
| `PATCH /tailnet/{tailnet}/settings` | Update tailnet settings | `feature_settings`; `policy_file`, `logs:network`, `networking_settings` for their settings |

## Services

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/services` | List all Services | `services:read` |
| `GET /tailnet/{tailnet}/services/{serviceName}` | Get a Service | `services:read` |
| `PUT /tailnet/{tailnet}/services/{serviceName}` | Update a Service | `services` |
| `DELETE /tailnet/{tailnet}/services/{serviceName}` | Delete a Service | `services` |
| `GET /tailnet/{tailnet}/services/{serviceName}/devices` | List devices hosting a Service | `services`, `devices:core` |
| `GET /tailnet/{tailnet}/services/{serviceName}/device/{deviceId}/approved` | Get approval status of Service on a device | `services`, `devices:core` |
| `POST /tailnet/{tailnet}/services/{serviceName}/device/{deviceId}/approved` | Update approval status of Service on a device | `services`, `devices:core` |

## OAuthApps

| Operation | Summary | Scope |
|---|---|---|
| `GET /tailnet/{tailnet}/oauth-apps` | List OAuth apps | `oauth_apps:read` |
| `POST /tailnet/{tailnet}/oauth-apps` | Create an OAuth app | `oauth_apps` |
| `GET /tailnet/{tailnet}/oauth-apps/{appId}` | Get OAuth app | `oauth_apps:read` |
| `PUT /tailnet/{tailnet}/oauth-apps/{appId}` | Update OAuth app | `oauth_apps` |
| `DELETE /tailnet/{tailnet}/oauth-apps/{appId}` | Delete OAuth app | `oauth_apps` |

## Organizations

| Operation | Summary | Scope |
|---|---|---|
| `DELETE /tailnet/{tailnet}` | Delete a tailnet | `all` |
| `GET /organizations/{organization}/tailnets` | List tailnets | `tailnets:read` |
| `POST /organizations/{organization}/tailnets` | Create a tailnet | `tailnets` |
