# Engineering guardrails

These constraints preserve the qualified mechanisms while moving toward a general-purpose product.

- Use actual native Zed engineering agents, not a simulated replacement. Keep the customized Zed source separate from ECC. Zed UI is optional for audit.
- All inference-dependent engineering qualification uses the live OSO Model Router. No mock inference, fabricated model responses or simulated fallback. Deterministic tests not requiring inference may run locally. Report real provider attempts, unknown cost and limitations accurately.
- ECC owns real Playwright browser execution and evidence; record browser configuration and relevant observations. Do not represent predetermined checks as autonomous exploratory QA.
- Separate implementation from independent validation; enforce distinct sessions, approved source scope and protected paths. Require verified evidence, not merely an agent's self-report.
- Maintain explicit authorization boundaries. Phase authorization should eventually cover routine scoped work; it does not automatically authorize unrelated writes, additional privileges or production deployment.
- Persist intent before consequential operations. Preserve immutable receipts and predecessor baselines; validate artifact bytes, scope, identities and permissions. Do not automatically replay uncertain operations. Reconcile only verifiable known outcomes, otherwise block and escalate.
- JEV is advisory. It cannot override failed checks or independently authorize promotion or production.
- Prepare and verify recovery before source promotion. Validate the promoted application and qualify actual restoration in isolation before accepting the new local baseline. Keep old historical evidence verifiable independent of the current registered tree.
- Avoid replacing historical records or silently accepting drift. Distinguish current application state from historical evidence.
- Keep runtime state, SQLite databases, secrets, provider credentials, local paths/configuration, raw inference archives, screenshots, private application/customer data, backups and generated dependencies out of public source control. Preserve them locally according to project evidence policy. Never export secrets as part of routine diagnostics.
- Do not mark unobserved live behavior as qualified. Report source-only and installed test results separately.
- Generalize fixed qualification contracts into reusable task/phase interfaces instead of adding application-specific controller branches. Use product-level acceptance criteria as the definition of progress.
