#!/usr/bin/env python3
"""Call the Tailscale API with a cached OAuth access token.

Credentials come from TAILSCALE_OAUTH_CLIENT_ID and TAILSCALE_OAUTH_CLIENT_SECRET,
or else from 1Password through "op read". They are resolved only when a new access
token is minted. The token is cached on disk and reused until fewer than five
minutes of its lifetime remain.

Exit codes: 0 success, 1 HTTP status 400 or above, 2 usage, credential, or network error.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.tailscale.com/api/v2"
TOKEN_URL = API_BASE + "/oauth/token"
ENV_CLIENT_ID = "TAILSCALE_OAUTH_CLIENT_ID"
ENV_CLIENT_SECRET = "TAILSCALE_OAUTH_CLIENT_SECRET"
OP_CLIENT_ID = "op://CI/Tailscale OAuth Credentials/Client ID"
OP_CLIENT_SECRET = "op://CI/Tailscale OAuth Credentials/Client secret"
REFRESH_MARGIN_SECONDS = 300
OP_TIMEOUT_SECONDS = 120
HTTP_TIMEOUT_SECONDS = 60
USER_AGENT = "tailscale-api-skill"
CACHE_FILE = os.path.join(tempfile.gettempdir(), "tailscale-api", "token.json")


class WrapperError(Exception):
    """A failure outside the API response itself; exits with status 2."""


def note(message: str) -> None:
    print(f"tailscale-api: {message}", file=sys.stderr)


# Credentials -----------------------------------------------------------------


def credential_source() -> str:
    has_id = bool(os.environ.get(ENV_CLIENT_ID))
    has_secret = bool(os.environ.get(ENV_CLIENT_SECRET))
    if has_id and has_secret:
        return "env"
    if has_id or has_secret:
        raise WrapperError(
            f"set both {ENV_CLIENT_ID} and {ENV_CLIENT_SECRET}, or neither to use 1Password"
        )
    return "op"


def op_read(reference: str) -> str:
    try:
        result = subprocess.run(
            ["op", "read", "--no-newline", reference],
            capture_output=True,
            text=True,
            timeout=OP_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        raise WrapperError(
            f"no credentials: set {ENV_CLIENT_ID} and {ENV_CLIENT_SECRET}, "
            "or install the 1Password CLI (op) to read the op:// references"
        ) from None
    except subprocess.TimeoutExpired:
        raise WrapperError(
            f"op read timed out after {OP_TIMEOUT_SECONDS}s for {reference!r}; "
            "approve the 1Password prompt or set the environment variables"
        ) from None
    if result.returncode != 0 or not result.stdout:
        raise WrapperError(
            f"op read failed for {reference!r}: {result.stderr.strip() or 'empty value'}; "
            f"sign in to 1Password or set {ENV_CLIENT_ID} and {ENV_CLIENT_SECRET}"
        )
    return result.stdout.strip()


def load_credentials(source: str) -> tuple[str, str]:
    if source == "env":
        return os.environ[ENV_CLIENT_ID].strip(), os.environ[ENV_CLIENT_SECRET].strip()
    return op_read(OP_CLIENT_ID), op_read(OP_CLIENT_SECRET)


# Token cache -----------------------------------------------------------------


def read_cache() -> dict | None:
    try:
        with open(CACHE_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not data.get("access_token"):
        return None
    return data


def cache_matches(cache: dict, source: str) -> bool:
    """A cached token is usable only if it came from the credentials this run would use."""
    if cache.get("source") != source:
        return False
    if source == "env":
        return cache.get("client_id") == os.environ[ENV_CLIENT_ID].strip()
    return True


def write_cache(data: dict) -> None:
    directory = os.path.dirname(CACHE_FILE)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    os.chmod(directory, 0o700)
    fd, temp_path = tempfile.mkstemp(dir=directory, prefix=".token-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.chmod(temp_path, 0o600)
        os.replace(temp_path, CACHE_FILE)
    except BaseException:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise


def drop_cache() -> None:
    try:
        os.unlink(CACHE_FILE)
    except FileNotFoundError:
        pass


def mint_token(source: str) -> dict:
    client_id, client_secret = load_credentials(source)
    form = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "client_credentials",
        }
    ).encode()
    request = urllib.request.Request(
        TOKEN_URL,
        data=form,
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    requested_at = time.time()
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace").strip()
        raise WrapperError(
            f"token endpoint returned HTTP {error.code} for {source} credentials: {detail}"
        ) from None
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise WrapperError(f"token request failed: {getattr(error, 'reason', error)}") from None
    if not isinstance(payload, dict) or not payload.get("access_token") or not payload.get("expires_in"):
        raise WrapperError("token endpoint response lacks access_token or expires_in")
    token = {
        "source": source,
        "client_id": client_id,
        "access_token": payload["access_token"],
        "token_type": payload.get("token_type", "Bearer"),
        "scope": payload.get("scope", ""),
        "minted_at": int(requested_at),
        "expires_at": int(requested_at + float(payload["expires_in"])),
    }
    write_cache(token)
    return token


def get_token(force_new: bool = False) -> tuple[dict, bool]:
    """Return (token, minted). Reuse the cache unless it is near expiry or from other credentials."""
    source = credential_source()
    if not force_new:
        cache = read_cache()
        if cache and cache_matches(cache, source):
            if cache.get("expires_at", 0) - time.time() >= REFRESH_MARGIN_SECONDS:
                return cache, False
    return mint_token(source), True


def describe_token(token: dict, minted: bool) -> dict:
    return {
        "state": "minted" if minted else "cached",
        "source": token["source"],
        "client_id": token["client_id"],
        "scope": token["scope"],
        "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(token["expires_at"])),
        "seconds_left": int(token["expires_at"] - time.time()),
    }


# Requests --------------------------------------------------------------------


def build_url(path: str, query: list[str]) -> str:
    if not path.startswith("/") or path.startswith("//"):
        raise WrapperError(f"path must start with a single '/', relative to {API_BASE}: {path!r}")
    if path.startswith("/api/v2/") or path == "/api/v2":
        path = path[len("/api/v2"):] or "/"
    url = API_BASE + path
    if query:
        pairs = []
        for item in query:
            key, sep, value = item.partition("=")
            if not sep or not key:
                raise WrapperError(f"--query expects KEY=VALUE, got {item!r}")
            pairs.append((key, value))
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(pairs)
    return url


def parse_headers(items: list[str]) -> dict[str, str]:
    headers = {}
    for item in items:
        name, sep, value = item.partition(":")
        if not sep or not name.strip():
            raise WrapperError(f"--header expects 'Name: value', got {item!r}")
        if name.strip().lower() == "authorization":
            raise WrapperError("the wrapper sets Authorization itself")
        headers[name.strip()] = value.strip()
    return headers


def read_body(data: str | None, data_file: str | None) -> bytes | None:
    if data is not None:
        return data.encode()
    if data_file is None:
        return None
    if data_file == "-":
        return sys.stdin.buffer.read()
    try:
        with open(data_file, "rb") as handle:
            return handle.read()
    except OSError as error:
        raise WrapperError(f"cannot read --data-file: {error}") from None


def send(method: str, url: str, headers: dict[str, str], body: bytes | None, token: dict):
    request = urllib.request.Request(url, data=body, method=method)
    request.add_header("User-Agent", USER_AGENT)
    request.add_header("Accept", "application/json")
    for name, value in headers.items():
        request.add_header(name, value)
    request.add_header("Authorization", f"Bearer {token['access_token']}")
    try:
        try:
            response = urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, response.reason, response.headers, response.read()
    except (OSError, http.client.HTTPException) as error:
        raise WrapperError(
            f"request failed without a complete response ({getattr(error, 'reason', error)}); "
            "a state-changing request may still have been applied"
        ) from None


def print_body(content: bytes, content_type: str) -> None:
    if not content:
        return
    if "json" in content_type and "hujson" not in content_type:
        try:
            print(json.dumps(json.loads(content), indent=2, ensure_ascii=False))
            return
        except ValueError:
            pass
    text = content.decode("utf-8", "replace")
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def command_request(args: argparse.Namespace) -> int:
    method = args.method.upper()
    url = build_url(args.path, args.query)
    headers = parse_headers(args.header)
    body = read_body(args.data, args.data_file)
    if body is not None and not any(name.lower() == "content-type" for name in headers):
        try:
            json.loads(body)
        except ValueError as error:
            raise WrapperError(
                f"request body is not valid JSON ({error}); pass --header 'Content-Type: ...' "
                "for other formats"
            ) from None
        headers["Content-Type"] = "application/json"

    token, minted = get_token()
    note(f"token {'minted' if minted else 'cached'}, {int(token['expires_at'] - time.time())}s left")
    status, reason, response_headers, content = send(method, url, headers, body, token)
    if status == 401 and not minted:
        note("HTTP 401 with a cached token; minting a new token and retrying once")
        drop_cache()
        token, minted = get_token(force_new=True)
        status, reason, response_headers, content = send(method, url, headers, body, token)

    if args.show_headers or status >= 400:
        note(f"HTTP {status} {reason}")
    if args.show_headers:
        for name, value in response_headers.items():
            print(f"{name}: {value}", file=sys.stderr)
    print_body(content, response_headers.get("Content-Type", ""))
    return 1 if status >= 400 else 0


def command_token(args: argparse.Namespace) -> int:
    if args.drop:
        drop_cache()
        print(json.dumps({"state": "dropped", "cache_file": CACHE_FILE}))
        return 0
    token, minted = get_token(force_new=args.refresh)
    print(json.dumps(describe_token(token, minted), indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    request = commands.add_parser("request", help="send one API request and print the response body")
    request.add_argument("method", help="HTTP method: GET, POST, PUT, PATCH, DELETE")
    request.add_argument("path", help="path under /api/v2, e.g. /tailnet/-/devices")
    request.add_argument("--query", "-q", action="append", default=[], metavar="KEY=VALUE", help="query parameter; repeatable")
    request.add_argument("--header", "-H", action="append", default=[], metavar="'NAME: VALUE'", help="extra request header; repeatable")
    body = request.add_mutually_exclusive_group()
    body.add_argument("--data", "-d", help="request body as a string (JSON unless Content-Type is set)")
    body.add_argument("--data-file", help="request body from a file, or - for stdin")
    request.add_argument("--show-headers", action="store_true", help="print the status line and response headers to stderr")
    request.set_defaults(handler=command_request)

    token = commands.add_parser("token", help="show the cached access token's metadata (never the token)")
    token_mode = token.add_mutually_exclusive_group()
    token_mode.add_argument("--refresh", action="store_true", help="mint a new access token now")
    token_mode.add_argument("--drop", action="store_true", help="delete the cached access token")
    token.set_defaults(handler=command_token)

    args = parser.parse_args()
    try:
        return args.handler(args)
    except (WrapperError, OSError) as error:
        note(f"error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
