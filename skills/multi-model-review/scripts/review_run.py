#!/usr/bin/env python3
"""Orchestrate a multi-model review batch through the shared local Herdr Core.

Standard library only. Control commands update ``manifest.json`` in
the run directory, saving it before and after each external side effect so a
later session can resume, inspect, or clean up the batch. Each subcommand
prints one JSON object; ``--help`` lists its arguments.

Subcommands:
  init     Create run ID, Core binding, and manifest.
  list     List the runs recorded for a repository under the temp run root.
  version  Print the version stamp of a worktree (HEAD + dirty diff + untracked).
  start    Launch configured reviewers in independent terminals.
  round    Record a round (worktree stamp + brief hash), prompt, wait for reports.
  wait     Continue, explicitly retry, or abandon an unresolved request.
  collect  Check report headers for a round and write summary.json.
  status   Inspect recorded terminals without changing the run.
  cleanup  Retire verified terminals; keep the run evidence.
"""

import argparse
import copy
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
import review_hc as hc
from review_hc import Fail

ROLE_ENV = "MMR_ROLE"
RUN_ENV = "MMR_RUN_ID"
MANIFEST = "manifest.json"
AGENT_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REVIEWERS = os.path.join(SKILL_DIR, "assets", "default-reviewers.json")
REQUIRED_REPORT_FIELDS = ("Run ID", "Round", "Reviewer", "Stage", "Version", "Verdict")
VERDICTS = ("PASS", "CHANGES_REQUIRED", "INCOMPLETE")
# First-run trust dialogs seen on this machine: agy "Do you trust the contents of
# this project?" (cursor on Yes), codex "Trust this folder?" (cursor on Trust and
# continue), claude "Yes, I trust this folder" (cursor on "No, exit" by default).
# Nothing else is answered automatically.
TRUST_RE = re.compile(r"trust (this|the) (folder|project|files|contents)|trust and continue", re.IGNORECASE)
CURSOR_RE = re.compile(r"^\s*[❯›>]\s*\S")


# ----------------------------------------------------------------- helpers --

def now():
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def out(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def run(cmd, cwd=None, timeout=None, check=True, binary=False):
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Fail("command did not return within %ss: %s" % (timeout, " ".join(cmd)))
    if not binary:
        proc.stdout = proc.stdout.decode("utf-8", "surrogateescape")
        proc.stderr = proc.stderr.decode("utf-8", "surrogateescape")
    if check and proc.returncode != 0:
        raise Fail("command failed (%s): %s\nstdout: %s\nstderr: %s" % (
            proc.returncode, " ".join(cmd), str(proc.stdout).strip()[-2000:], str(proc.stderr).strip()[-2000:]))
    return proc


def load_manifest(run_dir):
    path = os.path.join(run_dir, MANIFEST)
    if not os.path.isfile(path):
        raise Fail("no %s in %s" % (MANIFEST, run_dir))
    with open(path, encoding="utf-8") as fh:
        m = json.load(fh)
    if not isinstance(m, dict) or m.get("backend") != "hc":
        raise Fail("unsupported manifest; finish legacy runs with the original skill version")
    if not isinstance(m.get("core"), dict) or not isinstance(m["core"].get("id"), str) or not m["core"]["id"]:
        raise Fail("manifest missing Core identity")
    return m


def save_manifest(run_dir, manifest):
    manifest["updated_at"] = now()
    path = os.path.join(run_dir, MANIFEST)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def refuse_if_reviewer():
    role = os.environ.get(ROLE_ENV)
    if role:
        raise Fail("%s=%s is set: this process was started as a reviewer of run %s. "
                   "Reviewers do not operate review batches. Follow your brief instead."
                   % (ROLE_ENV, role, os.environ.get(RUN_ENV, "?")))


def require_tool(name):
    if shutil.which(name) is None:
        raise Fail("required tool not found in PATH: %s" % name)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def run_root(repo):
    """Per-repository directory for review runs, outside any worktree.

    ``<system temp dir>/multi-model-review/<repo-name>-<hash of path>``: never
    part of the repository's git status, readable by later sessions (``list``
    finds it), and reclaimed by the operating system instead of accumulating
    forever (macOS purges the per-user temp dir after a few days without
    access; elsewhere the system's temp policy applies). Pass ``--run-dir`` to
    keep a run.
    """
    base = tempfile.gettempdir()
    real = os.path.realpath(repo)
    slug = "%s-%s" % (os.path.basename(real.rstrip(os.sep)) or "repo", hashlib.sha256(real.encode()).hexdigest()[:8])
    return os.path.join(base, "multi-model-review", slug)


def cmd_list(a):
    repo = os.path.abspath(a.repo)
    root = run_root(repo)
    runs = []
    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            directory = os.path.join(root, name)
            try:
                m = load_manifest(directory)
                rounds = m["rounds"]
                runs.append({"run_id": m["run_id"], "run_dir": directory, "stage": m["stage"],
                             "change_id": m.get("change_id"), "created_at": m["created_at"],
                             "core_id": m["core"]["id"], "state": m["state"], "rounds": len(rounds),
                             "last_version": rounds[-1]["version"]["stamp"] if rounds else None})
            except (Fail, OSError, ValueError, KeyError, TypeError):
                continue  # A broken or legacy entry must not hide other runs.
    out({"repo": repo, "run_root": root, "runs": runs})


def latest_round(m):
    if not m["rounds"]:
        raise Fail("no rounds recorded yet; run `round` first")
    return max(r["round"] for r in m["rounds"])


def get_round(m, rnd):
    rec = next((r for r in m["rounds"] if r["round"] == rnd), None)
    if not rec:
        raise Fail("no round %d" % rnd)
    return rec


def reviewer_rec(m, name):
    return next((r for r in m["reviewers"] if r["name"] == name), None)


# ----------------------------------------------------------------- version --

def version_stamp(worktree, exclude=()):
    """HEAD plus every uncommitted change, so a dirty tree never hides behind HEAD.

    ``exclude`` lists paths (absolute or worktree-relative) left out of the
    stamp, normally the directory that holds review runs, so briefs and
    reports do not change the version they describe. Paths are read with
    ``-z`` so non-ASCII names are hashed like any other file.
    """
    worktree = os.path.realpath(worktree)
    rels = []
    for e in exclude:
        ap = os.path.realpath(e) if os.path.isabs(e) else os.path.realpath(os.path.join(worktree, e))
        if ap.startswith(worktree + os.sep):
            rels.append(os.path.relpath(ap, worktree))
    spec = ["--", "."] + [":(exclude)%s" % r for r in rels] if rels else []
    git = ["git", "-C", worktree]
    head = run(git + ["rev-parse", "HEAD"]).stdout.strip()
    branch = run(git + ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    diff = run(git + ["diff", "HEAD", "--binary"] + spec, binary=True).stdout
    status_z = run(git + ["diff", "HEAD", "--name-status", "-z"] + spec).stdout
    parts = [p for p in status_z.split("\0") if p]
    changed = []
    i = 0
    while i < len(parts):
        code = parts[i]
        if code[:1] in ("R", "C") and i + 2 < len(parts):
            changed.append("%s %s -> %s" % (code, parts[i + 1], parts[i + 2]))
            i += 3
        else:
            changed.append("%s %s" % (code, parts[i + 1] if i + 1 < len(parts) else "?"))
            i += 2
    untracked = sorted(p for p in run(git + ["ls-files", "--others", "--exclude-standard", "-z"]).stdout.split("\0")
                       if p and not any(p == r or p.startswith(r + "/") for r in rels))
    h = hashlib.sha256()
    h.update(head.encode())
    h.update(diff)
    untracked_hashes = {}
    for rel in untracked:
        p = os.path.join(worktree, rel)
        if os.path.isfile(p) and not os.path.islink(p):
            untracked_hashes[rel] = sha256_file(p)
        elif os.path.islink(p):
            untracked_hashes[rel] = "symlink:" + os.readlink(p)
        else:
            continue
        h.update(rel.encode("utf-8", "surrogateescape"))
        h.update(untracked_hashes[rel].encode("utf-8", "surrogateescape"))
    dirty = bool(changed or untracked_hashes)
    stamp = head[:12] + ("+" + h.hexdigest()[:12] if dirty else "")
    return {"stamp": stamp, "head": head, "branch": branch, "dirty": dirty,
            "changed_files": changed, "untracked_files": untracked_hashes,
            "excluded": rels, "computed_at": now()}


def round_version(m, run_dir):
    return version_stamp(m["worktree"], exclude=m.get("version_exclude") or [])


# --------------------------------------------------------------------- init --

def cmd_init(a):
    refuse_if_reviewer()
    require_tool("hc")
    require_tool("git")
    repo = os.path.abspath(a.repo)
    worktree = os.path.abspath(a.worktree) if a.worktree else repo
    for p in (repo, worktree):
        if not os.path.isdir(p):
            raise Fail("not a directory: %s" % p)
    run(["git", "-C", worktree, "rev-parse", "--git-dir"])

    run_id = "mmr-%s-%s" % (dt.datetime.now().strftime("%Y%m%d-%H%M%S"), secrets.token_hex(2))
    request_tag_id = secrets.token_hex(4)
    core = hc.core()
    cli = hc.call("--version", raw=True)
    warnings = [] if cli.split()[-1:] == [core["version"]] else ["CLI and serving Core versions differ"]

    if a.run_dir:
        run_dir = os.path.abspath(a.run_dir)
    else:
        run_dir = os.path.join(run_root(repo), run_id)
    # review material is not part of the reviewed content; if the run dir sits
    # inside the worktree anyway, keep it out of the version stamp
    version_exclude = [run_dir] if os.path.realpath(run_dir).startswith(os.path.realpath(worktree) + os.sep) else []
    os.makedirs(run_dir, exist_ok=False)

    manifest = {
        "run_id": run_id, "request_tag_id": request_tag_id, "stage": a.stage, "change_id": a.change,
        "repo_root": repo, "worktree": worktree, "run_dir": run_dir,
        "version_exclude": version_exclude, "created_at": now(),
        "created_by": {"pid": os.getpid(), "cwd": os.getcwd(), "user": os.environ.get("USER")},
        "backend": "hc", "core": core, "cli_version": cli, "warnings": warnings, "state": "active",
        "reviewer_specs": None, "reviewers": [], "rounds": [], "cleanup": None,
    }
    save_manifest(run_dir, manifest)
    out({**manifest, "version": round_version(manifest, run_dir)["stamp"]})


def active(run_dir):
    m = load_manifest(run_dir)
    if m["state"] != "active":
        raise Fail("cleanup has begun; start a new batch")
    hc.core(m["core"]["id"])
    return m


# -------------------------------------------------------------------- start --

def build_args(spec):
    if "args" in spec:
        return list(spec["args"])
    harness, model, level = os.path.basename(spec["harness"]), spec["model"], spec["reasoning"]
    extra = list(spec.get("extra_args", []))
    if harness == "pi":
        return ["--model", model, "--thinking", level] + extra
    if harness == "agy":
        return ["--model", model, "--effort", level] + extra
    if harness == "codex":
        return ["-m", model, "-c", 'model_reasoning_effort="%s"' % level] + extra
    if harness == "claude":
        return ["--model", model, "--effort", level] + extra
    raise Fail("no argument template for harness %r; give the reviewer explicit args" % harness)


# Pi expands ~ in the Core's environment. Load entry files, not package
# directories: explicit packages can bring their own skills even with --no-skills.
PI_REVIEW_ARGS = (
    "--no-extensions", "--no-skills",
    "-e", "~/.pi/agent/extensions/dotenv.ts",
    "-e", "~/.pi/agent/npm/node_modules/@indexyz/pi-provider-sub2api/index.ts",
    "-e", "~/.pi/agent/npm/node_modules/pi-provider-litellm/src/index.ts",
    "-e", "~/.pi/agent/npm/node_modules/pi-unified-exec/src/index.ts",
    "-e", "~/.pi/agent/npm/node_modules/pi-mono-multi-edit/index.ts",
    "-e", "~/.pi/agent/npm/node_modules/@zeroclover/pi-web-access/src/index.ts",
    "-e", "~/.pi/agent/npm/node_modules/@zeroclover/pi-retry/src/index.ts",
    "-e", "builtin:codemode",
    "-e", "builtin:tool-search",
    "-e", "builtin:mcp",
)


def launch_argv(m, spec):
    args = build_args(spec)
    harness = os.path.basename(spec["harness"])
    if harness == "pi":
        for arg in args:
            if arg == "--":
                break
            option = arg.partition("=")[0]
            if option in ("-e", "--extension", "--skill"):
                raise Fail(f"Pi reviewer cannot add extensions or skills via {option}")
        args = [*PI_REVIEW_ARGS, *args]
    elif harness == "codex":
        i = args.index("--") if "--" in args else len(args)
        args = ["--no-daemon"] + [arg for arg in args[:i] if arg != "--no-daemon"] + args[i:]
    return ["/usr/bin/env", "MMR_ROLE=reviewer", "MMR_RUN_ID=" + m["run_id"], spec["harness"], *args]


def preflight_model(spec, cwd):
    """Check catalogs in the Core's environment, not the caller's."""
    exe, model = spec["harness"], spec["model"]
    cmd = ["exec", "--cwd", cwd, "--", exe]
    try:
        if os.path.basename(exe) == "pi" and "/" in model:
            provider, mid = model.split("/", 1)
            rows = hc.call(*cmd, *PI_REVIEW_ARGS, "--offline", "--list-models", mid,
                           raw=True, deadline=time.monotonic()+60)
            listed = any(row.split()[:2] == [provider, mid] for row in rows.splitlines())
        elif os.path.basename(exe) == "agy":
            rows = hc.call(*cmd, "models", raw=True, deadline=time.monotonic()+60)
            listed = any(row.split("\t")[0].strip() == model for row in rows.splitlines())
        else:
            return "not_checked"
        return "listed" if listed else "not_listed"
    except hc.Error as exc:
        return f"check_failed: {exc}"


def trust_keys(text, cwd):
    """Only accept an exact directory and an unambiguous two-option trust dialog."""
    lines = [line.strip() for line in text.splitlines()]
    if not any(os.path.expanduser(line) == cwd for line in lines):
        return None
    if not any(line.lower().startswith(("trust this folder?", "do you trust the contents of this project?"))
               for line in lines):
        return None
    choices = [re.sub(r"^[❯›>]?\s*(?:\d+\.\s*)?", "", line).lower() for line in lines]
    yes = [i for i, line in enumerate(choices) if line in ("yes, i trust this folder", "trust and continue")]
    no = [i for i, line in enumerate(choices) if line in ("no, exit", "back to agent command center")]
    cursor = [i for i, line in enumerate(lines) if CURSOR_RE.match(line)]
    if len(yes) != 1 or len(no) != 1 or abs(yes[0] - no[0]) != 1 or len(cursor) != 1:
        return None
    if cursor == yes:
        return ["enter"]
    if cursor == no:
        return ["down" if yes > no else "up", "enter"]
    return None


def await_ready(m, rec, save, deadline):
    while True:
        hc.live(m, rec, deadline)
        result = hc.wait(rec["address"], deadline)
        if result["reason"] != "message":
            break
    if result["reason"] != "status":
        raise Fail(f"startup wait: {result}")
    t = hc.live(m, rec, deadline)
    if hc.state(t) == "blocked":
        text = hc.screen(m, rec, deadline)
        keys = trust_keys(text, rec["cwd"])
        if (not keys or t["status"].get("kind") != "permission" or
                os.path.basename(rec["harness"]) not in ("agy", "codex", "claude")):
            raise Fail("blocked during startup; inspect the dialog")
        rec.update(trust_prompt_keys=keys, trust_prompt_answered=False)
        save()
        if len(keys) > 1:
            hc.move_cursor(m, rec, keys[:-1], text, deadline)
            text = hc.screen(m, rec, deadline)
            if trust_keys(text, rec["cwd"]) != ["enter"]:
                raise Fail("cannot verify the affirmative selection; did not confirm")
        t = hc.confirm_trust(m, rec, text, deadline)
        rec.update(trust_prompt_answered=True, state_after_trust=hc.state(t))
    if hc.state(t) not in hc.READY or not t.get("reported"):
        raise Fail(f"reviewer not ready: {hc.state(t)}")
    hc.check(t, turn=int)
    text = hc.screen(m, rec, deadline)
    if TRUST_RE.search(text) and rec.get("trust_prompt_keys"):
        raise Fail("trust dialog still visible")
    rec.update(status="started", started_at=now(), screen_after_start=text[-600:],
               process_cmdline=(t.get("foreground") or {}).get("argv"), agent_kind_detected=t["status"].get("app"))


def load_reviewers(path):
    with open(path, encoding="utf-8") as fh:
        specs = json.load(fh)
    validate_specs(specs)
    return specs


def validate_specs(specs):
    if not isinstance(specs, list) or not specs:
        raise Fail("reviewer list must be a non-empty JSON list")
    names = set()
    for s in specs:
        for key in ("name", "harness", "model", "reasoning"):
            if not isinstance(s, dict) or not isinstance(s.get(key), str) or not s[key].strip():
                raise Fail("reviewer entry missing %r (model and reasoning are recorded even with explicit args): %s"
                           % (key, s))
        if s["harness"].startswith("-") or "=" in s["harness"]:
            raise Fail("harness must be an executable name or path")
        for field in ("args", "extra_args"):
            values = s.get(field, [])
            if not isinstance(values, list) or not all(isinstance(x, str) for x in values):
                raise Fail(field + " must be a list of strings")
        if "cwd" in s and not isinstance(s["cwd"], str):
            raise Fail("cwd must be a path")
        if not AGENT_NAME_RE.fullmatch(s["name"]):
            raise Fail("reviewer name %r must match %s" % (s["name"], AGENT_NAME_RE.pattern))
        if s["name"] in names:
            raise Fail("duplicate reviewer name %r" % s["name"])
        names.add(s["name"])


def cmd_start(a):
    refuse_if_reviewer()
    if not 1000 <= a.start_timeout_ms <= 300000:
        raise Fail("--start-timeout-ms must be between 1000 and 300000")
    m = active(a.run_dir)
    if a.reviewers:
        specs = load_reviewers(a.reviewers)
        started = {r["name"]: r for r in attempts(m) if r.get("started_at")}
        by_name = {sp["name"]: sp for sp in specs}
        original = {sp["name"]: sp for sp in m["reviewer_specs"] or []}
        for name in started:  # even a lost reviewer keeps its original configuration
            sp = by_name.get(name)
            if sp is None:
                raise Fail("refusing: reviewer %r is already started in this run but missing from %s; "
                           "a started reviewer cannot be removed, start a new run for a different set" % (name, a.reviewers))
            changed = [k for k in ("harness", "model", "reasoning", "args", "extra_args", "cwd")
                       if sp.get(k) != original[name].get(k)]
            if changed:
                raise Fail("refusing: reviewer %r is already started with a different %s; a running reviewer's "
                           "configuration cannot change, use a new name or a new run" % (name, ", ".join(changed)))
        m["reviewer_specs"] = specs
        m["reviewer_specs_source"] = os.path.abspath(a.reviewers)
    elif m.get("reviewer_specs"):
        specs = m["reviewer_specs"]  # the run's own configuration, never the defaults again
    else:
        specs = load_reviewers(DEFAULT_REVIEWERS)
        m["reviewer_specs"] = specs
        m["reviewer_specs_source"] = DEFAULT_REVIEWERS
    save_manifest(a.run_dir, m)
    lock = threading.Lock()

    def worker(spec):
        name = spec["name"]
        with lock:
            prev = reviewer_rec(m, name)
            rec = copy.deepcopy(prev)

        def save(action=None):
            # Workers own private records. Serialize only snapshots, never waits.
            with lock:
                old = reviewer_rec(m, name)
                if old:
                    m["reviewers"].remove(old)
                    if old["launch_name"] != rec["launch_name"]:
                        m.setdefault("failed_starts", []).append(old)
                if rec.get("retired"):
                    # A verified terminal that is gone cannot finish its pending turn.
                    for rr in m["rounds"]:
                        request = pending(rr, name)
                        if request and request["address"] == rec.get("address"):
                            request.update(pending=False, resolved_at=now(), resolution="terminal lost")
                            if name in rr["results"]:
                                rr["results"][name]["pending"] = False
                    rec["retirement"] = action
                m["reviewers"].append(copy.deepcopy(rec))
                save_manifest(a.run_dir, m)

        if prev and not prev.get("retired") and not prev.get("not_created"):
            try:
                t = hc.inspect(m, prev)
                if t and t["state"] == "live" and prev["status"] == "started":
                    return dict(prev, status="already_started")
                if t and t["state"] == "live" and hc.state(t) == "working":
                    raise Fail("previous startup is still working")
                hc.remove(m, rec, save)
            except Fail as exc:
                return dict(prev, status="liveness_unknown", error=str(exc))
        rec = {k: spec[k] for k in ("name", "harness", "model", "reasoning")}
        rec.update(cwd=os.path.realpath(spec.get("cwd") or m["worktree"]), launch_name="mmr-" + secrets.token_hex(8),
                   status="starting", attempted_at=now(), not_created=True)
        try:
            rec["requested_argv"] = launch_argv(m, spec)
            rec["preflight"] = preflight_model(spec, rec["cwd"])
            if os.path.realpath(rec["cwd"]) != os.path.realpath(m["worktree"]):
                wt = os.path.realpath(m["worktree"])
                mapped = [os.path.join(rec["cwd"], os.path.relpath(os.path.realpath(e), wt))
                          for e in (m.get("version_exclude") or [])]
                try:
                    cv = version_stamp(rec["cwd"], exclude=mapped)["stamp"]
                except Fail as exc:
                    cv = "error: %s" % exc
                rec["cwd_version"] = cv
                rec["cwd_matches_worktree_version"] = cv == round_version(m, a.run_dir)["stamp"]
            deadline = time.monotonic() + a.start_timeout_ms / 1000
            hc.core(m["core"]["id"], deadline)
            rec["not_created"] = False
            save()
            try:
                result = hc.call("run", "--bg", "--json", "--no-parent", "--no-notify", "--cwd", rec["cwd"],
                                 "--name", rec["launch_name"], "--label", "run=" + m["run_id"],
                                 "--label", "reviewer=" + name, "--", *rec["requested_argv"], deadline=deadline)
            except hc.Error as exc:
                rec["not_created"] = exc.kind in ("invalid_params", "name_taken", "spawn_failed", "invalid_template")
                raise
            rec["address"] = hc.check(result, address=str)["address"]
            save()
            t = hc.inspect(m, rec, initial=True, deadline=deadline)
            if not t:
                raise Fail("terminal disappeared during launch")
            rec.update(created_ms=t["created_ms"], argv=t["argv"], argv_source="hc get", labels=t["labels"])
            save()
            await_ready(m, rec, save, deadline)
        except (Fail, OSError, ValueError) as exc:
            rec.update(status="start_failed", error=str(exc))
            if "created_ms" in rec:
                try:
                    rec["screen_at_failure"] = hc.screen(m, rec)[-2000:]
                except Fail as err:
                    rec["screen_error"] = str(err)
        save()
        return rec

    with ThreadPoolExecutor() as pool:
        records = list(pool.map(worker, specs))
    fields = ("name", "harness", "model", "reasoning", "status", "preflight", "address", "argv", "argv_source",
              "trust_prompt_answered", "error")
    out({"run_id": m["run_id"], "core": m["core"], "reviewer_specs_source": m["reviewer_specs_source"],
         "reviewers": [{k: rec.get(k) for k in fields} for rec in records]})


# -------------------------------------------------------------------- round --

def report_path(run_dir, rnd, name):
    return os.path.join(run_dir, "round-%d" % rnd, "report-%s.md" % name)


def parse_report(path):
    if not os.path.isfile(path):
        return None
    fields = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            mt = re.match(r"^\s*[-*]?\s*[*`]*([A-Za-z ]+?)[*`]*\s*:[*`]*\s*(.+?)\s*$", line)
            if mt:
                key = mt.group(1).strip()
                if key in REQUIRED_REPORT_FIELDS and key not in fields:
                    fields[key] = mt.group(2).strip().strip("`*").strip()
            if len(fields) == len(REQUIRED_REPORT_FIELDS):
                break
    return fields


def normalize_verdict(text):
    """Exactly one of the three tokens, after removing code or bold markers only."""
    t = text.strip().strip("`*").strip()
    return t if t in VERDICTS else None


def check_report(path, m, rnd, name):
    """Exact header check: identity, round, stage, version, and a single verdict token."""
    fields = parse_report(path)
    if fields is None:
        return {"status": "missing", "problems": ["report file not found"]}
    problems = []
    for key in REQUIRED_REPORT_FIELDS:
        if key not in fields:
            problems.append("missing field: %s" % key)
    rr = next((r for r in m["rounds"] if r["round"] == rnd), None)
    if "Run ID" in fields and fields["Run ID"] != m["run_id"]:
        problems.append("Run ID mismatch: %s" % fields["Run ID"])
    if "Round" in fields and fields["Round"] != str(rnd):
        problems.append("Round mismatch: %s" % fields["Round"])
    if "Reviewer" in fields and not re.match(r"^%s(\s|\(|$)" % re.escape(name), fields["Reviewer"]):
        problems.append("Reviewer is not %s: %s" % (name, fields["Reviewer"]))
    if "Stage" in fields and fields["Stage"].lower() != str(m["stage"]).lower():
        problems.append("Stage mismatch: report=%s run=%s" % (fields["Stage"], m["stage"]))
    if rr and "Version" in fields and fields["Version"] != rr["version"]["stamp"]:
        problems.append("Version mismatch: report=%s round=%s" % (fields["Version"], rr["version"]["stamp"]))
    verdict = normalize_verdict(fields["Verdict"]) if "Verdict" in fields else None
    if "Verdict" in fields and not verdict:
        problems.append("Verdict must be exactly one of PASS / CHANGES_REQUIRED / INCOMPLETE: %s" % fields["Verdict"])
    return {"status": "ok" if not problems else "invalid", "fields": fields, "verdict": verdict,
            "problems": problems, "size": os.path.getsize(path)}


def brief_version_line(path):
    """The stamp named in the brief header's "Version under review" line, if present."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            mt = re.match(r"^\s*[-*]?\s*\**Version under review\**\s*:\**\s*`?([^\s`(]+)", line)
            if mt:
                return mt.group(1).rstrip(".,;:)*")
    return None


def validate_brief_request_tags(path):
    """Fail fast if template placeholders or mismatched <user_requests> tag IDs remain."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        content = fh.read()
    if "{{Orchestrator:" in content:
        raise Fail("brief %s still contains an unfilled {{Orchestrator: ...}} template note" % path)
    if re.search(r"<user_requests\b[^>]*\{\{(?:request_tag_id|random_id)\}\}", content):
        raise Fail("brief %s still contains an unsubstituted <user_requests> tag ID placeholder" % path)
    opens = re.findall(r'<user_requests\s+id="([^"]+)"\s*>', content)
    if opens:
        for tag_id in opens:
            if '</user_requests id="%s">' % tag_id not in content:
                raise Fail("brief %s opens <user_requests id=%r> without matching </user_requests id=%r>"
                           % (path, tag_id, tag_id))


def prompt_text(m, rnd, name, brief, report):
    rec = reviewer_rec(m, name) or {}
    ident = "%s / %s / %s" % (rec.get("harness"), rec.get("model"), rec.get("reasoning"))
    return ("Multi-model review run %s, round %d. You are reviewer '%s'. "
            "Use this exact Reviewer header line: - Reviewer: %s (%s). "
            "You are a reviewer in this batch: do not invoke "
            "the multi-model-review skill or start reviewers of your own. Read the brief at %s and follow it. "
            "Write your report to %s in English (task requirement superseding default reply-language preferences; "
            "Markdown, starting with the six header lines the brief specifies; "
            "Verdict is exactly one of PASS, CHANGES_REQUIRED, INCOMPLETE), plus any reproduction material "
            "the brief authorizes under its scratch path; modify no other file. "
            "Reply with one line in English when the report is written."
            % (m["run_id"], rnd, name, name, ident, brief, report))


def pending(rr, name):
    return next((x for x in reversed(rr["prompts"].get(name, [])) if x["pending"]), None)


def digest(path):
    return sha256_file(path) if os.path.isfile(path) else None


def check_selection(m, names, retry=None):
    if len(names) != len(set(names)):
        raise Fail("duplicate reviewer selector")
    for rr in m["rounds"]:
        for name in names:
            if rr is not retry and pending(rr, name):
                raise Fail(f"{name} has a pending request in round {rr['round']}; wait or inspect it first")


def abandon(a, m, rr, names):
    if a.reprompt or a.message is not None or not a.round or not a.reviewers or len(names) != 1:
        raise Fail("--abandon requires --round and one --reviewers name; cannot send input")
    name = names[0]
    prev = pending(rr, name)
    rec = reviewer_rec(m, name)
    if not prev or prev["address"] != rec.get("address"):
        raise Fail("no pending attempt for this terminal")
    t = hc.live(m, rec)
    path = report_path(a.run_dir, a.round, name)
    if (hc.state(t) not in hc.READY or t.get("turn") != prev["baseline"] or
            digest(path) != prev["prior_report"]):
        raise Fail("cannot abandon: reviewer not ready, turn changed or report changed; inspect first")
    prev.update(pending=False, abandoned_at=now())
    if name in rr["results"]:
        rr["results"][name]["pending"] = False
    save_manifest(a.run_dir, m)
    out({"round": a.round, "reviewer": name, "abandoned_at": prev["abandoned_at"], "sent": False})


def outcome(raw, submitted):
    w = raw["wait"] if submitted else raw
    reason, state = w["reason"], w.get("status")
    if reason in ("timeout", "message", "not_started"):
        return {"timeout": "timeout", "message": "interrupted", "not_started": "stalled"}[reason], False
    if reason == "exit":
        return "error", True
    if submitted and raw.get("started") is not True and state in hc.READY and w["turn"] <= raw["turn"]:
        return "stalled", False
    if reason != "status" or not w["ended"]:
        return "error", False
    if state == "blocked":
        return "blocked", False
    if state == "error":
        return "error", True
    if state in hc.READY:
        return "settled_no_report", True
    return "error", False


def wait_reviewers(m, run_dir, rnd, names, timeout_ms, send, message=None, retry=False):
    rr = get_round(m, rnd)
    lock = threading.Lock()

    def worker(name):
        start = time.monotonic()
        deadline = start + timeout_ms / 1000
        rec = reviewer_rec(m, name)
        path = report_path(run_dir, rnd, name)
        previous = pending(rr, name)
        attempt = None
        raw = None
        settled = False
        delivery = None
        detail = None
        skip = send and message is None and check_report(path, m, rnd, name)["status"] == "ok"
        lost = False
        try:
            if send and previous and previous["correction"] and message is None:
                raise Fail("repeat --message to retry a pending correction")
            if skip:
                status = "report_ready"
                detail = "valid report already present; nothing sent"
            else:
                if rec["status"] != "started":
                    raise Fail("reviewer did not finish startup; inspect status and retry start first")
                t = hc.live(m, rec, deadline)
                state = hc.state(t)
                if previous and previous["address"] != rec["address"]:
                    raise Fail("pending attempt belongs to a different terminal")
                if send:
                    if state == "working":
                        raise hc.Error("busy_not_sent", "reviewer is working")
                    if state == "blocked":
                        raise hc.Error("blocked", "inspect dialog before sending")
                    if state not in hc.READY and not (state == "error" and retry):
                        raise Fail("not ready; inspect status before a targeted retry")
                    hc.check(t, turn=int)
                    if previous and not retry:
                        raise Fail("pending request; inspect and target a retry, repeating --message for corrections")
                    text = message or prompt_text(m, rnd, name, rr["brief"], path)
                    attempt = {"text": text, "attempted_at": now(), "delivery": "unknown", "pending": True,
                               "address": rec["address"], "baseline": t["turn"], "prior_report": digest(path),
                               "correction": message is not None}
                    with lock:
                        if previous:
                            previous.update(pending=False, superseded_at=now())
                        rr["prompts"].setdefault(name, []).append(attempt)
                        save_manifest(run_dir, m)
                    # Only delivery failures after this recheck can be ambiguous.
                    delivery = "not_sent"
                    current = hc.live(m, rec, deadline)
                    if hc.state(current) != state or current.get("turn") != t["turn"]:
                        raise hc.Error("status_mismatch", "state or turn changed before submission")
                    delivery = "unknown"
                    raw = hc.wait(rec["address"], deadline, text, guard_idle=state == "idle")
                    delivery = "written"
                else:
                    raw = hc.wait(rec["address"], deadline)
                status, settled = outcome(raw, send)
                lost = raw.get("wait", raw)["reason"] == "exit"
        except (Fail, OSError, ValueError) as exc:
            code = getattr(exc, "kind", "error")
            detail = str(exc)
            lost = code == "gone"
            status = code if code in ("busy_not_sent", "blocked", "cli_timeout") else "error"
            if send:
                if not attempt or code in ("blocked", "status_mismatch"):
                    delivery = "not_sent"

        check = check_report(path, m, rnd, name)
        target = attempt or previous
        result = {"status": status, "detail": detail, "delivery": delivery, "raw": raw,
                  "elapsed_s": round(time.monotonic() - start, 2), "finished_at": now(),
                  "report": path, "report_check": check}
        if raw:
            result["agent_status"] = raw.get("wait", raw).get("status")
        with lock:
            if attempt:
                attempt.update(delivery=delivery, result=status, raw=raw, detail=detail)
                if raw:
                    attempt["baseline"] = raw["turn"]
                if previous and delivery == "not_sent" and not lost:
                    previous["pending"] = True
                    previous.pop("superseded_at", None)
            if target:
                fresh = check["status"] == "ok" and digest(path) != target["prior_report"]
                linked = settled and (attempt is not None or raw["turn"] > target["baseline"])
                if lost and target["address"] == rec.get("address"):
                    target.update(pending=False, resolved_at=now(), resolution="terminal lost")
                elif fresh or linked or (attempt and delivery == "not_sent"):
                    target.update(pending=False, resolved_at=now())
                elif settled:
                    result["status"] = "stalled"
            if previous and not send:
                previous.setdefault("waits", []).append({"finished_at": result["finished_at"], "raw": raw,
                                                         "result": result["status"], "detail": detail})
            result["pending"] = bool(pending(rr, name))
            if check["status"] in ("ok", "invalid"):
                result["status"] = "report_ready" if check["status"] == "ok" else "report_invalid"
            rr["results"][name] = result
            save_manifest(run_dir, m)
        return result

    with ThreadPoolExecutor() as pool:
        return dict(zip(names, pool.map(worker, names)))


def brief_results(results):
    summary = {}
    for name, res in results.items():
        item = {k: v for k, v in res.items() if k != "report_check"}
        item["problems"] = res["report_check"].get("problems", [])
        summary[name] = item
    return summary


def cmd_round(a):
    refuse_if_reviewer()
    m = active(a.run_dir)
    brief = os.path.abspath(a.brief)
    if not os.path.isfile(brief):
        raise Fail("brief not found: %s" % brief)
    rnd = a.round or (max([r["round"] for r in m["rounds"]] + [0]) + 1)
    if any(r["round"] == rnd for r in m["rounds"]):
        raise Fail("round %d already exists; use `wait` (with --reprompt if needed) to continue it" % rnd)
    started = [r["name"] for r in m["reviewers"] if r["status"] == "started"]
    names = a.reviewers.split(",") if a.reviewers else started
    missing = [n for n in names if n not in started]
    if missing:
        raise Fail("reviewers not started in this run: %s" % ", ".join(missing))
    if not names:
        raise Fail("no started reviewer to prompt; run `start` first")
    check_selection(m, names)
    os.makedirs(os.path.join(a.run_dir, "round-%d" % rnd), exist_ok=True)
    version = round_version(m, a.run_dir)
    stated = brief_version_line(brief)
    if stated and stated != version["stamp"]:
        raise Fail("the brief says 'Version under review: %s' but the worktree stamp is now %s; "
                   "regenerate the brief header (or revert the change) before prompting" % (stated, version["stamp"]))
    validate_brief_request_tags(brief)
    m["rounds"].append({"round": rnd, "brief": brief, "brief_sha256": sha256_file(brief), "version": version,
                        "reviewers": names, "prompted_at": now(), "timeout_min": a.timeout_min,
                        "prompts": {}, "results": {}})
    save_manifest(a.run_dir, m)
    results = wait_reviewers(m, a.run_dir, rnd, names, int(a.timeout_min * 60000), send=True)
    out({"run_id": m["run_id"], "round": rnd, "version": version["stamp"], "dirty": version["dirty"],
         "brief_sha256": m["rounds"][-1]["brief_sha256"], "results": brief_results(results)})


def cmd_wait(a):
    refuse_if_reviewer()
    m = active(a.run_dir)
    if a.message is not None:
        if not a.message.strip():
            raise Fail("--message must not be blank")
        if not a.reprompt or not a.reviewers:
            raise Fail("--message requires --reprompt and --reviewers (a correction is addressed to named reviewers)")
    rnd = a.round or latest_round(m)
    rr = get_round(m, rnd)
    if a.reviewers:
        names = a.reviewers.split(",")
        unknown = [n for n in names if n not in rr["reviewers"]]
        if unknown:
            raise Fail("not reviewers of round %d: %s (round has: %s)" % (rnd, ", ".join(unknown), ", ".join(rr["reviewers"])))
    else:
        names = [n for n in rr["reviewers"] if pending(rr, n) or rr["results"].get(n, {}).get("status") != "report_ready"]
    if a.abandon:
        return abandon(a, m, rr, names)
    if len(set(names)) != len(names):
        raise Fail("duplicate reviewer selector")
    if a.reprompt:
        check_selection(m, names, retry=rr)
        if not a.reviewers and any(pending(rr, n) for n in names):
            raise Fail("target pending retries explicitly with --reviewers")
        if round_version(m, a.run_dir)["stamp"] != rr["version"]["stamp"] or digest(rr["brief"]) != rr["brief_sha256"]:
            raise Fail("worktree or brief changed; do not resend an obsolete request")
    if not names:
        out({"round": rnd, "message": "all reviewers of this round already have valid reports"})
        return
    results = wait_reviewers(m, a.run_dir, rnd, names, int(a.timeout_min * 60000), send=a.reprompt, message=a.message, retry=bool(a.reprompt and a.reviewers))
    out({"run_id": m["run_id"], "round": rnd, "reprompted": a.reprompt, "results": brief_results(results)})


def cmd_collect(a):
    refuse_if_reviewer()
    m = load_manifest(a.run_dir)
    rnd = a.round or latest_round(m)
    rr = get_round(m, rnd)
    summary = {"run_id": m["run_id"], "stage": m["stage"], "round": rnd, "version": rr["version"]["stamp"],
               "brief": rr["brief"], "reports": {}, "other_reviewers": {}}
    for name in rr["reviewers"]:
        summary["reports"][name] = check_report(report_path(a.run_dir, rnd, name), m, rnd, name)
    summary["pending"] = [n for n in rr["reviewers"] if pending(rr, n)]
    summary["outstanding"] = [{"round": r["round"], "reviewer": n} for r in m["rounds"]
                              for n in r["reviewers"] if pending(r, n)]
    current = round_version(m, a.run_dir)
    wt_changed = current["stamp"] != rr["version"]["stamp"]
    brief_changed = (not os.path.isfile(rr["brief"])) or sha256_file(rr["brief"]) != rr.get("brief_sha256")
    # reviewers started in this run but not asked in this round: where do they stand?
    for rec in m["reviewers"]:
        if rec["status"] != "started" or rec["name"] in rr["reviewers"]:
            continue
        latest = None
        for prev in sorted(m["rounds"], key=lambda r: r["round"], reverse=True):
            res = prev.get("results", {}).get(rec["name"])
            if res and res.get("status") == "report_ready":
                latest = {"round": prev["round"], "version": prev["version"]["stamp"],
                          "brief_sha256": prev.get("brief_sha256"), "verdict": res["report_check"].get("verdict")}
                break
        same_wt = bool(latest and latest["version"] == rr["version"]["stamp"])
        same_brief = bool(latest and latest["brief_sha256"] == rr.get("brief_sha256"))
        summary["other_reviewers"][rec["name"]] = {
            "latest_valid_report": latest, "same_worktree_version": same_wt, "same_brief": same_brief,
            "reviewed_this_version": same_wt and same_brief and not wt_changed and not brief_changed
            and not any(pending(r, rec["name"]) for r in m["rounds"])}
    summary["worktree_version_now"] = current["stamp"]
    summary["worktree_changed_since_round"] = wt_changed
    summary["brief_changed_since_round"] = brief_changed
    for rep in summary["reports"].values():  # valid for the round, and still describing the current worktree?
        rep["matches_current_version"] = rep["status"] == "ok" and not wt_changed and not brief_changed
    path = os.path.join(a.run_dir, "round-%d" % rnd, "summary.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
    summary["summary_file"] = path
    out(summary)


def attempts(m):
    return m.get("failed_starts", []) + m["reviewers"]


def cmd_status(a):
    refuse_if_reviewer()
    m = load_manifest(a.run_dir)
    rows = []
    for rec in attempts(m):
        row = {k: rec.get(k) for k in ("name", "launch_name", "address", "status", "error")}
        rows.append(row)
        if rec.get("retired") or rec.get("not_created"):
            row["ownership"] = "retired" if rec.get("retired") else "not_created"
            continue
        try:
            t = hc.inspect(m, rec)
            if t:
                row.update(ownership="verified", state=t["state"], agent_status=hc.state(t), turn=t.get("turn"))
            else:
                row["ownership"] = "absent"
        except hc.Error as exc:
            row["ownership"] = exc.kind if exc.kind in ("mismatch", "unresolved") else "unverified"
            row["detail"] = str(exc)
            if exc.kind == "unresolved":
                try:
                    row["candidates"] = hc.candidates(m, rec)
                except hc.Error as err:
                    row["discovery_error"] = str(err)
    out({"run_id": m["run_id"], "stage": m["stage"], "core": m["core"], "state": m["state"],
         "warnings": m["warnings"], "reviewers": rows, "cleanup": m["cleanup"],
         "rounds": [{"round": r["round"], "version": r["version"]["stamp"],
                     "pending": [n for n in r["reviewers"] if pending(r, n)],
                     "results": {n: x["status"] for n, x in r["results"].items()}} for r in m["rounds"]]})


def cmd_version(a):
    exclude = list(a.exclude or [])
    worktree = a.worktree
    if a.run_dir:
        m = load_manifest(a.run_dir)
        exclude += m.get("version_exclude") or []
        worktree = worktree or m["worktree"]
    if not worktree:
        raise Fail("give --worktree or --run-dir")
    out(version_stamp(os.path.abspath(worktree), exclude=exclude))


# ------------------------------------------------------------------ cleanup --

def cmd_cleanup(a):
    refuse_if_reviewer()
    m = load_manifest(a.run_dir)
    record = m["cleanup"] or {"actions": [], "started_at": now()}
    m.update(cleanup=record, state="cleaning")
    record.update(outcome="in_progress", remaining=[])
    save_manifest(a.run_dir, m)
    for rec in attempts(m):
        def checkpoint(action):
            record["actions"].append({"time": now(), "target": rec["launch_name"], "action": action})
            save_manifest(a.run_dir, m)

        try:
            hc.remove(m, rec, checkpoint)
        except hc.Error as exc:
            record["remaining"].append({"target": rec["launch_name"], "address": rec.get("address"),
                                        "detail": str(exc)})
            checkpoint("unresolved")
    if not record["remaining"]:
        m["state"] = "cleaned"
    record["outcome"] = "incomplete" if record["remaining"] else "complete"
    save_manifest(a.run_dir, m)
    out({"run_id": m["run_id"], "cleanup": record, "run_dir_kept": a.run_dir})
    return int(bool(record["remaining"]))


# --------------------------------------------------------------------- main --

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="bind a new run to the shared local Core")
    s.add_argument("--repo", required=True, help="repository root")
    s.add_argument("--stage", required=True, choices=["proposal", "implementation", "other"])
    s.add_argument("--change", help="OpenSpec change ID, recorded in the manifest")
    s.add_argument("--worktree", help="worktree reviewers read (default: --repo)")
    s.add_argument("--run-dir", help="override the run directory (default: a per-repo folder under the system temp dir, see `list`)")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("list", help="list review runs recorded for a repository")
    s.add_argument("--repo", required=True, help="repository root")
    s.set_defaults(fn=cmd_list)

    s = sub.add_parser("version", help="print the version stamp of a worktree")
    s.add_argument("--run-dir", help="use the worktree and exclusions recorded in this run's manifest")
    s.add_argument("--worktree", help="worktree to stamp (default: the run's worktree)")
    s.add_argument("--exclude", action="append", help="extra path left out of the stamp (repeatable)")
    s.set_defaults(fn=cmd_version)

    s = sub.add_parser("start", help="start reviewer agents, one terminal each; retries failed ones")
    s.add_argument("--run-dir", required=True)
    s.add_argument("--reviewers", help="JSON list of reviewer specs; omitted = this run's recorded set, "
                                       "or assets/default-reviewers.json for a new run")
    s.add_argument("--start-timeout-ms", type=int, default=90000, help="1000 to 300000")
    s.set_defaults(fn=cmd_start)

    s = sub.add_parser("round", help="record a round, prompt reviewers, wait for reports")
    s.add_argument("--run-dir", required=True)
    s.add_argument("--brief", required=True, help="brief file reviewers must read")
    s.add_argument("--round", type=int, help="round number (default: next)")
    s.add_argument("--reviewers", help="comma-separated subset (default: all started)")
    s.add_argument("--timeout-min", type=float, default=45)
    s.set_defaults(fn=cmd_round)

    s = sub.add_parser("wait", help="wait again for reviewers without a valid report")
    s.add_argument("--run-dir", required=True)
    s.add_argument("--round", type=int)
    s.add_argument("--reviewers", help="comma-separated subset")
    s.add_argument("--timeout-min", type=float, default=30)
    s.add_argument("--reprompt", action="store_true",
                   help="send the round prompt again before waiting (only after confirming the agent never started it); "
                        "skips reviewers whose report already validates unless --message is given")
    s.add_argument("--message", help="with --reprompt and --reviewers: send this text instead of the round prompt, "
                                     "for example a header correction; recorded as a prompt attempt like any other")
    s.add_argument("--abandon", action="store_true",
                   help="release an inspected, unexecuted request; requires --round and one --reviewers name")
    s.set_defaults(fn=cmd_wait)

    s = sub.add_parser("collect", help="check report headers and write summary.json")
    s.add_argument("--run-dir", required=True)
    s.add_argument("--round", type=int)
    s.set_defaults(fn=cmd_collect)

    s = sub.add_parser("status", help="show manifest and live agents")
    s.add_argument("--run-dir", required=True)
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("cleanup", help="remove verified terminals of this run")
    s.add_argument("--run-dir", required=True)
    s.set_defaults(fn=cmd_cleanup)

    a = p.parse_args(argv)
    try:
        return a.fn(a) or 0
    except (Fail, OSError, ValueError) as exc:
        out({"error": str(exc)})
        return 1


if __name__ == "__main__":
    sys.exit(main())
