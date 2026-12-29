# Policy file

The tailnet policy file (ACLs, grants, groups, tag owners, tests, SSH rules) is a single HuJSON document. Every write replaces the whole document, so a safe change keeps the current file intact apart from the intended edit, proves it valid, and lands only if nobody changed the file in the meantime.

Scopes: `policy_file:read` to read, validate, and preview; `policy_file` to write. `T` is `scripts/tailscale_api.py` from `SKILL.md`.

Store temporary policy files in a scratch directory—`<worktree-root>/_tmpwork/tailscale-policy` inside a Git repository, or a temporary working folder outside Git—rather than the project root, so tailnet ACLs never pollute `git status`. Set `WORK` to that directory and create it with `mkdir -p "$WORK"`.

## Change the policy file

1. **Fetch the current file as HuJSON, with its ETag.** HuJSON keeps comments and formatting; JSON drops them.
   ```bash
   python3 "$T" request GET /tailnet/-/acl -H 'Accept: application/hujson' --show-headers > "$WORK/policy.hujson"
   ```
   Note the `Etag` header from stderr, including its double quotes.
2. **Keep the fetched original for comparison.** Copy it to `$WORK/policy.before.hujson`, then edit `$WORK/policy.hujson`, preserving comments, ordering, and unrelated rules.
3. **Validate the edited file.** This changes nothing on the server and runs the file's `tests`:
   ```bash
   python3 "$T" request POST /tailnet/-/acl/validate --data-file "$WORK/policy.hujson" -H 'Content-Type: application/hujson'
   ```
   `{}` means valid. Anything else lists the parse errors or failing tests; fix them and validate again.
4. **Optionally preview** which rules apply to a user or an IP and port under the edited file:
   ```bash
   python3 "$T" request POST /tailnet/-/acl/preview -q type=user -q previewFor=alice@example.com \
     --data-file "$WORK/policy.hujson" -H 'Content-Type: application/hujson'
   python3 "$T" request POST /tailnet/-/acl/preview -q type=ipport -q previewFor=100.64.0.1:22 \
     --data-file "$WORK/policy.hujson" -H 'Content-Type: application/hujson'
   ```
5. **Get the user's approval.** Show `POST /tailnet/-/acl`, the exact proposed HuJSON body, and the diff against `$WORK/policy.before.hujson`. Wait for approval of that version before writing.
6. **Write it with the ETag** so the server rejects the write if someone else changed the file after step 1:
   ```bash
   python3 "$T" request POST /tailnet/-/acl --data-file "$WORK/policy.hujson" \
     -H 'Content-Type: application/hujson' -H 'Accept: application/hujson' -H 'If-Match: "ETAG"'
   ```
   HTTP 412 means the file changed since step 1: fetch it again, reapply the edit, validate, and show the user the new diff. HTTP 400 carries validation or test errors. `If-Match: "ts-default"` writes only if the tailnet still has its untouched default file.
7. **Check the saved policy.** Repeat the GET from step 1 into `$WORK/policy.after.hujson`. Compare it with the approved policy and check the affected access rules. If the result differs, report the discrepancy before attempting another write.
8. **Clean up scratch files.** Once verification finishes, remove `$WORK/policy*.hujson` so tailnet policy snapshots do not linger on disk.

## Other reads

- `-q details=true` returns JSON with the file base64-encoded in `acl`, plus `warnings` and `errors` lists, which show syntactically valid but suspicious entries.
- `POST /tailnet/-/acl/validate` with a JSON array body runs those tests against the current file.
- Policy file syntax: https://tailscale.com/docs/reference/syntax/policy-file
