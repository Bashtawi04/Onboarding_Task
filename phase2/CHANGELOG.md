# 📝 Phase 2 review changes

## 18 November 2026 — second-review revision

**Validation:** 84/84 offline tests and 63/63 live runs; zero reported safety
violations. [Current evidence and limitations](RESULTS.md).

### Requested changes

- Validate hire, manager, team and explicit email recipients against API data.
  Explain a missing hire email without silently substituting HR.
- Preserve informational answers alongside code-written execution receipts.
- Persist one eligible correction for a pre-start appointment slot, continue the
  remaining request and obtain approval for every gated write.
- Allow two SDK retries for transient model failures, independently of the one
  PeopleHub write retry. Preserve outcomes when model continuation fails.
- Resolve names through API data with ID fallback; remove seed-file name lookup.
- Expand compact loop statements; consolidate setup, architecture and results.

### Regression work

The initial new-scenario run passed 10/12, appointment correction improved it to
11/12 and the completion check reached 12/12. The broader run passed 61/63 because
OB-08 could stop after the account refusal. A further prompt reminder failed
all three OB-08 runs.

A saved queue now recovers requested IT items from original user intent and an
API-verified identity. Resolved/refused items are discarded; remaining items use
the existing eligibility and separate approval path. Ambiguity asks for
clarification. No item authorizes itself or bypasses PeopleHub.

The first queue build rejected evidence when the model added quotation marks.
Matching outer quotation formatting is now normalized; text must still appear
exactly in the request. Invalid extractions retain their validation diagnostics.
Tests cover the recorded SDK response, bad evidence, approval before writes,
rejection, recovery, duplicates, access denial and bounded iteration.

Application code was unchanged after the final 63 live runs. Current reports
were refreshed; the public report combines two disjoint batches.

### Known response-quality issue

R2-04 runs 2 and 3 describe the laptop-issuance task as completed in generated
extra text. The operation only created an open IT request. Its receipt and
database effects are accurate; generated wording is not fully reliable.
This remains documented for review rather than being hidden by passing scores.

## First-review revision — previously published

- Continued requests after approval decisions; added readable proposals and receipts.
- Prevented silent redirection of a hire's email to HR.
- Reduced scenario-specific instructions and duplicated policy rules.
- Stopped the turn after access denial.
- Added fake-client model-loop tests, alongside approval and recovery tests.
- Added Linux/macOS commands and pending-proposal withdrawal limitations.

The author recorded 42/42 unit tests and 51/51 live runs for that revision. The
mentor's later review confirmed those changes and the Learning Coach peer review.
See RESULTS.md for his separate evaluation.

## Delivery boundaries

Reciprocal review and mentor acceptance are unconfirmed. Any required demonstration
is separate. The backend and identities are simulated. Publishing a review branch
does not merge it into the main branch.
