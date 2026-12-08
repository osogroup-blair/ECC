# Alpha.7g.3b: bounded owner-controlled rollback

This release supports exactly one recorded qualification-app promotion, with a
single modified `application/src/index.html`. No generic file restoration or
inference. Existing promotion and post-promotion receipts are not overwritten.

1. Explicitly confirm the full promotion outcome hash in the Acceptance Report.
2. Run disposable rollback qualification. ECC materializes an exact promoted
   tree under `project/runtime/rollback/<id>/fixture`, using the verified candidate
   and original permissions. It records durable intent, invokes the same atomic
   reverse replacement used for registered rollback, checks the original tree,
   and runs fresh baseline browser/API checks against the restored fixture.
3. Retain the verified registered application. The fixture must pass before a
   separately authorized registered rollback can be executed. No automatic
   rollback follows qualification. Stop other application processes and writers
   before any registered restoration.
4. A registered rollback restores original bytes and original modes, verifies
   all registered files, and runs the baseline browser suite on registered source.
   Baseline tests expect Clear to be absent, and test existing update behavior.
   Restored source without functional verification is not marked verified.

SQLite tables `project_rollback_intents`, `project_rollback_outcomes`, and
`project_rollback_checks` are immutable. Fixture and registered scopes are
single-use. No automated replay. An unresolved restoration can be reconciled
read-only when the entire tree is exactly before or after; any unexpected
entry requires manual inspection. No second browser attempt after interruption
or failure in this release. Existing promotion lifecycle mutation lock remains
until baseline progression. Production acceptance remains false. Filesystem
checks assume a trusted local controller user and exclusive source writers;
ACLs, xattrs, external application state, and power-loss qualification are not
covered. Earlier post-promotion current-eligibility views may become blocked
after intentional registered rollback; use the separate rollback receipts and
consolidated effective application state.
