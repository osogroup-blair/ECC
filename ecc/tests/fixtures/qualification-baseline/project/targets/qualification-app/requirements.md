# Proposed requirements for the first project-bound exercise

- R01: GET `/api/health` returns HTTP 200 and JSON with `status: ok`.
- R02: GET `/` renders a labeled message input and Update button.
- R03: Submitting nonblank text displays its trimmed value; submitting blank text displays an error and does not replace the previous result.
- R04 (new capability, not implemented): add a Clear button that resets the input, result and error without a page reload.
- R05: preserve health endpoint and existing message behavior after any change.

These are proposed qualification requirements; a saved source snapshot is not proof that any requirement passed.
