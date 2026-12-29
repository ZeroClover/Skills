"""Bounded, local Herdr Core operations for the review runner."""

import json
import os
import re
import select
import subprocess
import time


class Fail(Exception):
    pass


class Error(Fail):
    def __init__(self, kind, detail):
        self.kind = kind
        super().__init__(f"{kind}: {detail}")


LOCAL = re.compile(r"t[a-z0-9]+")
READY = ("idle", "done")


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise Error("cli_timeout", "deadline expired")
    return seconds


def environment():
    env = os.environ.copy()
    env.pop("HC_TERMINAL_ID", None)
    return env


def check(obj, **fields):
    if not isinstance(obj, dict) or any(type(obj.get(k)) is not typ for k, typ in fields.items()):
        raise Error("unverified", "unexpected hc response; expected " + ", ".join(fields))
    return obj


def call(*args, deadline=None, raw=False):
    timeout = remaining(deadline) if deadline is not None else 15
    try:
        p = subprocess.run(["hc", *args], capture_output=True, text=True, errors="replace",
                           env=environment(), timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Error("cli_timeout", f"hc {args[0]} did not return")
    except OSError as exc:
        raise Error("unavailable", str(exc))
    if p.returncode:
        try:
            err = json.loads(p.stderr)["error"]
            raise Error(err["kind"], err["message"])
        except (ValueError, KeyError, TypeError):
            raise Error("cli_error", f"hc {args[0]} exited {p.returncode}: {p.stderr.strip()[-300:]}")
    if raw:
        return p.stdout.strip()
    try:
        return check(json.loads(p.stdout))
    except ValueError:
        raise Error("unverified", f"hc {args[0]} returned invalid JSON")


def core(expected=None, deadline=None):
    info = check(call("server", "status", "--json", deadline=deadline), core=dict, version=str)
    cid = check(info["core"], id=str)["id"]
    if not cid or (expected is not None and cid != expected):
        raise Error("mismatch", "different Core; use the original local endpoint")
    return {"id": cid, "version": info["version"]}


def state(t):
    return (t.get("status") or {}).get("state")


def inspect(m, rec, *, initial=False, deadline=None):
    """None means confirmed absent on the same Core. Never return a foreign record."""
    cid = m["core"]["id"]
    core(cid, deadline)
    addr = rec.get("address")
    if not addr:
        raise Error("unresolved", "launch has no recorded address; inspect candidates manually")
    if not LOCAL.fullmatch(addr):
        raise Error("mismatch", "not a local terminal address")
    try:
        t = call("get", "--json", addr, deadline=deadline)
    except Error as exc:
        if exc.kind != "not_found":
            raise
        core(cid, deadline)
        return None
    check(t, address=str, created_ms=int, argv=list, cwd=str, labels=dict, state=str)
    if (t["address"] != addr or t.get("name") != rec["launch_name"] or
            t["labels"].get("run") != m["run_id"] or t["labels"].get("reviewer") != rec["name"] or
            t["cwd"] != rec["cwd"] or t["argv"] != rec["requested_argv"]):
        raise Error("mismatch", "terminal does not match launch intent")
    if not initial:
        if rec.get("created_ms") is None:
            raise Error("unresolved", "incomplete launch identity; inspect manually")
        if rec["created_ms"] != t["created_ms"] or rec.get("argv") != t["argv"]:
            raise Error("mismatch", "terminal creation time or arguments changed")
    if t.get("reason") == "spawn_pending":
        raise Error("unresolved", "spawn still pending")
    if t["state"] not in ("live", "finished"):
        raise Error("unverified", "unknown terminal lifecycle")
    if t.get("status") is not None:
        check(t["status"], state=str)
    return t


def live(m, rec, deadline=None):
    t = inspect(m, rec, deadline=deadline)
    if not t or t["state"] != "live":
        raise Error("gone", "reviewer missing or finished; inspect status before retrying start")
    return t


def candidates(m, rec):
    core(m["core"]["id"])
    data = call("ls", "--all", "--json", "--label", "run=" + m["run_id"], "--label", "reviewer=" + rec["name"])
    return [t["address"] for t in check(data, terminals=list)["terminals"]
            if t.get("name") == rec["launch_name"] and LOCAL.fullmatch(t.get("address", ""))]


def remove(m, rec, checkpoint):
    if rec.get("retired") or rec.get("not_created"):
        return
    t = inspect(m, rec)
    if t and t["state"] == "live":
        call("kill", "--json", rec["address"])
        checkpoint("killed")
        t = inspect(m, rec)
    if t:
        if t["state"] != "finished":
            raise Error("unverified", "terminal has not finished")
        result = call("rm", "--json", rec["address"])
        if result.get("removed") != rec["address"]:
            raise Error("unverified", "removal not confirmed")
    rec["retired"] = True
    checkpoint("removed" if t else "absent")


def screen(m, rec, deadline=None):
    if not inspect(m, rec, deadline=deadline):
        raise Error("gone", "terminal no longer exists")
    data = call("read", "--json", "--lines", "0", rec["address"], deadline=deadline)
    return check(data, text=str)["text"]


def wait(addr, deadline, message=None, guard_idle=False):
    seconds = str(remaining(deadline))
    if message is None:
        result = call("wait", "--json", "--timeout", seconds, addr, deadline=deadline + 1)
        outcome = result
    else:
        guard = ["--if", "idle"] if guard_idle else []
        # hc starts its wait after delivery and startup detection. Bound that
        # overhead separately; a long human draft still leaves delivery unknown.
        result = call("send", "--json", "--wait", "--timeout", seconds, *guard, "--", addr, message,
                      deadline=deadline + 8)
        outcome = check(result, turn=int, wait=dict)["wait"]
    check(outcome, ended=bool, reason=str, terminal=str, turn=int)
    if outcome["terminal"] != addr:
        raise Error("unverified", "unexpected wait target")
    return result


def move_cursor(m, rec, keys, original, deadline):
    if screen(m, rec, deadline) != original or state(live(m, rec, deadline)) != "blocked":
        raise Fail("startup dialog changed; nothing sent")
    call("keys", "--json", "--", rec["address"], *keys, deadline=deadline)


def confirm_trust(m, rec, original, deadline):
    """A plain wait returns immediately on the old blocked state. Listen before typing."""
    addr = rec["address"]
    live(m, rec, deadline)
    with subprocess.Popen(["hc", "events", "--json", "--terminal", addr], env=environment(),
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as events:
        try:
            move_cursor(m, rec, ["enter"], original, deadline)
            while True:
                t = live(m, rec, deadline)
                if state(t) in READY or state(t) == "error":
                    return t
                if state(t) == "blocked" and screen(m, rec, deadline) != original:
                    # A different dialog must never receive more input.
                    return live(m, rec, deadline)
                readable, _, _ = select.select([events.stdout], [], [], max(0, remaining(deadline) - 0.15))
                if not readable or not os.read(events.stdout.fileno(), 65536):
                    return live(m, rec, deadline)
        finally:
            events.terminate()
            try:
                events.wait(timeout=1)
            except subprocess.TimeoutExpired:
                events.kill()
