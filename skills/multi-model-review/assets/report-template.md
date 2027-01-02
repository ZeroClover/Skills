# Review report

- Run ID: {{run_id}}
- Round: {{round}}
- Reviewer: {{reviewer_name}} ({{harness}} / {{model}} / {{reasoning}})
- Stage: {{proposal | implementation | other}}
- Version: {{version_stamp}}
- Verdict: {{PASS | CHANGES_REQUIRED | INCOMPLETE}}

Keep the six header lines above exactly in this form. The orchestrator parses them and accepts the report when Run ID, Round, Reviewer, Stage, and Version match the round and Verdict is exactly one token: PASS, CHANGES_REQUIRED, or INCOMPLETE. Write the rest in English (a task requirement superseding default reply-language preferences), quoting user requirements in their original language where the wording matters. Write each item as one direct claim followed by its evidence, so the orchestrator can check it straight from the report.

## Scope and verification

- Requirement coverage: whether the brief's effective-requirements list faithfully covers the original user requests; name each omission, drift, or unmarked interpretation.
- Dimensions checked: confirm which review dimensions from the brief were inspected (group clean dimensions onto one compact `Inspected, no issues:` line without inventing findings).
- Inspected: files, specs, commands, and interfaces, with the version.
- Verification run: each command with its actual result.
- Unverified: each area you could not check, with the reason, so it is counted as unverified.

## Blocking issues

Issues that prevent acceptance of the current stage. Give each a stable ID (`{{reviewer_name}}-B1`, `-B2`, ...) and state:

- Review dimension and the requirement or constraint it violates, quoted or referenced to its source.
- Location and evidence that the trigger is practically reachable under supported operating conditions (real producer, caller, or untrusted boundary), or the applicable contract that rules out the current behavior.
- Expected versus actual behavior or concrete maintenance cost, and why this prevents acceptance.
- Evidence in its most direct form: a quoted requirement or spec line, a `file:line`, a command with its actual output, a realistic minimal counterexample grounded in supported inputs, or for external dependencies the evidence source and level (per the brief's evidence ranking) or lack of a stable interface.

## Non-blocking findings

Realistic, concrete costs or risks that do not prevent acceptance (`{{reviewer_name}}-N1`, ...). Give the same practical reachability and evidence as above, explaining why acceptance still holds. Omit contrived inputs, practically unreachable edge cases, speculative hardening, and preferences.

## Items to confirm

For each unresolved acceptance question (`{{reviewer_name}}-Q1`, ...), give the supporting evidence, the missing fact, and how the answer affects acceptance. List other verification gaps only under “Unverified”.

## Conclusion

The verdict and the issue IDs it rests on. PASS means no blocking issues at the inspected version. CHANGES_REQUIRED means at least one blocking issue. INCOMPLETE means required verification could not be performed.
