# Local execution runtime (Alpha.7e.3a)

The package contains the extracted, bounded local subprocess supervisor. Existing controller owns locks, durable stage events, cleanup verification, completion gates and evidence. Existing Python subreaper remains unchanged. No extra service, dependencies, automatic replay or scheduler. The supervisor accepts a stage allowlist supplied by the host controller. Future checkpoints and adapter interface expansion are separate work; there is no Temporal adapter or in-flight remote recovery here.

## Local checkpoints (Alpha.7e.3d)

`checkpoints.mjs` is an additive SQLite receipt store with SHA-256 binding to the exact execution intent and private artifact bytes. The ECC domain adapter in `ecc/controller/project-checkpoints.mjs` captures only controller-authorized input, completed host observations plus compiled prompt, and controller-committed engineering outcome. Capture is not triggered by a stage-start event alone. Failed browser observations can be retained for independent validation, never interpreted as success. Existing controller validation/acceptance and cleanup gates remain authoritative.

Receipts are immutable per run/stage, survive restart, and can be rechecked on disk with a read-only endpoint. `recorded` means the receipt was committed and its metadata is intact; `verified` means the files were also rechecked at the displayed timestamp. A recheck does not rerun tests, resume Zed, retrieve a remote response, refund a reservation, or authorize inference. Historical runs have no new receipts; there is no backfill. Missing checkpoints never convert unknown outcomes to known ones. New runs still use existing explicit authorization and fresh browser/API checks. No task skipping or automatic replay is implemented. The package has no scheduler, queue, distributed runtime or Temporal dependency.

The table is created on controller startup; no existing tables or historical rows are rewritten by the installer. If a controller crashes between an existing authoritative outcome commit and its supplementary checkpoint receipt, the authoritative outcome remains in force and the checkpoint remains absent.
