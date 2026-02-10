# Cryptographic Trust

**What It Does**

- Signs key artifacts with deterministic HMAC signatures.
- Verifies signatures offline before install, upgrade, or on demand.
- Writes advisory trust status to `security/trust_status.json`.

**What It Does Not Do**

- No blocking behavior.
- No cloud dependencies.
- No remote key escrow.

**Human Control**

- Humans choose when to sign and verify.
- Results are visible and advisory-only.
