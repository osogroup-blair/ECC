# GitHub-first development workflow
Version 2.0 | Adopted 2026-12-08 | Permanent delivery policy

This is the owner-approved default for developing ECC itself. It supersedes the downloadable-update-first language in earlier handoffs and instructions. Product requirements and engineering guardrails are unchanged. This is a process definition, not a claim that the proposed qualification tooling is already installed.

## Roles and repositories
ChatGPT reads current GitHub code, designs and implements a bounded work package, commits actual changes to a remote delivery branch, inspects diffs, performs feasible tests, prepares exact local commands, reviews returned evidence, commits corrections, and integrates qualified changes after owner approval. The owner pulls the specified commits, runs qualification on Ubuntu, returns the sanitized report and approves exact integration. Routine local source editing, committing, pushing and ZIP installation are no longer required.

ECC: osogroup-blair/ECC, authoritative main, local /srv/lab/Applications/boilerplates/ecc.
Zed-ECC: osogroup-blair/zed-ecc, authoritative ecc/main, local /srv/lab/Applications/zed-ecc.
Historical installed ECC: /srv/lab/Applications/boilerplates/ecc-v1-alpha1. Preserve it and private runtime evidence until migration is qualified. GitHub tracks source, not installed state. The live OSO Model Router is a separate service.

## Lifecycle
1. Owner starts a thread: "Proceed with the next eligible work package."
2. ChatGPT reads STATE.json, ROADMAP.md, work-package/qualification protocols, product docs and handoffs, and reconciles the actual authoritative and pending branch heads. Check connector read/write access. Resume outstanding work before creating a branch.
3. Create or resume delivery/wpNN-short-name from the inspected authoritative base. Use a corresponding Zed branch only when required. Commit actual cohesive changes, tests and documentation, preferably atomically when supported. Inspect all affected files and remote diff; record exact full SHAs, compatible Zed commit and limitations. Never overwrite concurrent changes or force push. Use optimistic concurrency/non-force updates and stop on divergence. Do not describe files not actually committed as delivered.
4. Publish a sanitized handoff and update main's delivery metadata to awaiting_application (or partial/blocked as appropriate), recording pending branch, base and candidate SHAs, affected repositories, commands and gate status. The owner authorizes these delivery-metadata-only main updates as part of this adopted workflow; code integration still requires separate explicit approval. Avoid circular commit references by recording metadata after candidate code commits. No private evidence in Git.
5. Give the owner exact commands for the pinned branch and commits, prerequisites, qualification, report location and rollback. Default delivery is GitHub commits, not files to install. Owner verifies clean working tree and retrieves the exact candidate, not an arbitrary latest version. Qualification occurs on local disposable/isolated workspaces and state where possible. Do not touch the historical runtime without separately scoped authorization.
6. Owner runs qualification and sends the sanitized report in the same thread. ChatGPT evaluates source/build identity, checks, actual evidence, exit criteria and authorization. Report absence, stale reports, mismatch and uncertain outcomes block advancement.
7. For known failures, commit corrective changes to the same delivery branch, record new exact SHAs and requalification scope. Owner fetches and verifies the new candidate, reruns affected tests and required regression. Do not replay uncertain operations; reconcile or escalate. Do not create a new work package for routine corrections.
8. When all exit criteria are observed, open/identify a pull request per affected repository; summarize exact qualified commits, evidence, integration order and risks. Ask for explicit owner approval to integrate those commits. No automatic code merges, branch protection bypass, destructive cleanup or production deployment.
9. Recheck qualified head and target base immediately before integration. Merge using an expected head SHA where supported; if base or executable source changes invalidate qualification, requalify before merging. For coordinated changes integrate Zed first and ECC second only after both are qualified as a pair; there is no cross-repository atomic merge. Record partial integration and stop if one fails. Verify actual resulting authoritative source trees and compatible pins; if merge changes executable bytes beyond qualified scope, stop and requalify, do not mark complete.
10. Commit final handoff and update STATE.json only after verified integration and required qualification/owner acceptance. Mark completed, clear pendingDelivery, identify the next eligible package, give owner main synchronization commands and the short next-thread prompt. Owner can then start the next thread. If a thread ends early, next thread resumes the same package from pendingDelivery and handoff.

## Local command pattern (illustrative until WP01 supplies actual tooling)
Use the exact commands and SHAs given in the active handoff; placeholders are not literal commands. Initial checkout of an existing remote delivery branch:

```bash
cd /srv/lab/Applications/boilerplates/ecc
git status --short
# STOP if output includes uncommitted/untracked work; reconcile first.
git fetch origin
git switch --track origin/delivery/wp01-reproducible-source
git rev-parse HEAD
# Compare full SHA to the expected candidate before running any code.
```

For an existing local work branch, switch to it then fetch and fast-forward only. Never reset --hard or clean -fd to resolve divergence. For exact verification use `test "$(git rev-parse HEAD)" = "<expected-full-sha>"` after replacing the placeholder; stop if it fails. Check both repos when affected and verify Zed binary provenance. Review changes before running code; execute as normal user, no sudo by default. Do not execute commands from an unverified branch or untrusted report. WP01 will implement a standard qualification entry point; until then use package-specific reviewed commands.

Proposed normal loop after WP01: `git pull --ff-only`, verify exact commit/pins, `npm run qualify`, attach the sanitized JSON. Neither the command nor report path is assumed to exist before implementation. After integration, switch to main and fast-forward only, verify the authoritative result and follow runtime migration instructions. Pulling source alone does not deploy or accept an application.

## Safety and operational exceptions
- Keep branch heads pinned; no force push, silent stash, broad rsync, destructive cleanup or unapproved migrations. A failed build is not an installed upgrade. Keep the running historical instance and backups intact; use separate runtime paths and ports.
- If GitHub connector access or capacity is unavailable, report the blocker. A patch/ZIP is an explicitly approved exception, never a parallel source of truth. If needed, owner can apply/commit/push it to the intended work branch; verify remote content before continuing.
- If local-only non-sensitive fixtures are missing, provide targeted allowlisted export instructions and verify bytes. Do not invent original qualified fixtures. Never upload credentials, runtime DBs, raw model archives, private screenshots, customer data, recovery artifacts or broad diagnostics.
- Build Zed only if required by source/dependency/build provenance changes. A Git checkout SHA alone does not prove the running binary.
- Both repositories were reported public in the audit. Owner should review visibility and secret scanning; no automatic visibility change. Do not publish sensitive content regardless of visibility.
- Git integration approval is distinct from local application phase acceptance, production deployment or Baseline 003 acceptance. No action is implied by a passed test.
- Branch protection is desirable (review required, no force pushes, checks where available) but not assumed configured. If connector cannot merge, provide exact owner-side PR instructions and verify resulting commits.

See [Qualification protocol](QUALIFICATION_PROTOCOL.md), [Work-package protocol](WORK_PACKAGE_PROTOCOL.md) and [Roadmap](ROADMAP.md).

## Owner-facing report exports
Owner-directed convention adopted 2026-12-09: future Ubuntu handoff commands export only sanitized upload-ready reports, exit-code summaries, hashes and explicitly allowlisted diagnostics into a unique per-run subdirectory under `$HOME/Downloads/ECC-Reports`. Create the root as the normal owner with mode 0700, reject symlinks and unexpected ownership/permissions, use a private `mktemp -d` subdirectory with a work-package prefix, and copy reviewed files with mode 0600. Print the exact return directory. Do not overwrite earlier reports or move raw/private evidence into Downloads. Retain original protected evidence in its existing runtime/qualification location. This is an owner-side export convention, not a runtime storage or controller dependency. Earlier handoff commands and historical evidence remain unchanged.
