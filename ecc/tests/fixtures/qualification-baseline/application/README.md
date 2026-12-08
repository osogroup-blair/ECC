# Disposable qualification application

Source lives in `src/`. This fixture is prebuilt, not agent-generated. Run via ECC qualification; the controller allocates a loopback port and executes the trusted validation runner. Standalone: `APP_PORT=4320 node application/src/server.mjs` from repo root. No database or production services. Replace with a genuine target application after native execution qualification.
