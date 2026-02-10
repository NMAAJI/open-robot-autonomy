# RFC Process

RFCs are required for significant changes, new subsystems, or major behavioral
adjustments. The goal is to keep decisions transparent, auditable, and aligned
with the project’s advisory-only safety model.

## When You Need an RFC
- Architecture changes
- New cross-cutting features
- Changes to safety, governance, or trust guarantees

## RFC Flow
1. Create a new RFC directory under `rfcs/` with a short, descriptive name.
2. Include a `README.md` describing the proposal, scope, and risks.
3. Submit a pull request for discussion and review.
4. Project Lead approval is required before merge.

## Required Sections
- Summary
- Motivation
- Design
- Safety Impact
- Alternatives
- Rollout Plan
