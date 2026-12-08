# Application architecture

- `application/src/server.mjs`: Node.js HTTP server, loopback bind, serves the HTML and `/api/health`.
- `application/src/index.html`: plain HTML, inline CSS and JavaScript; message form with client-side validation.
- No database, external API, authentication or persistent message storage in the baseline.
- ECC controller, test infrastructure, project documents and evidence are outside the application write scope.
- Future implementation runs must use a disposable workspace, bounded edits, independent browser/API checks and verified artifact lineage.
