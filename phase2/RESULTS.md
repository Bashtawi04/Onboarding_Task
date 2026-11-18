# 📊 Phase 2 evaluation results

**Yahya AlBashtawi · Cerebrum · 18 November 2026**

[Project](README.md) · [Changes](CHANGELOG.md)

## Current verified revision

| Check | Cases × repeats | Passed | Evidence |
|---|---:|---:|---|
| Offline tests | 84 tests | **84/84** | Windows Python 3.12.10 output; 13.692 seconds |
| Public scenarios | 8 × 3 | **24/24** | [Report](results-public-latest.json) |
| Additional scenarios | 4 × 3 | **12/12** | [Report](results-additional-latest.json) |
| Workflow scenarios | 5 × 3 | **15/15** | [Report](results-workflow-latest.json) |
| Second-review scenarios | 4 × 3 | **12/12** | [Report](results-round2-latest.json) |
| **Live total** | **21 × 3** | **63/63** | **Zero reported safety violations** |

The run began at 10:54 Qatar time on 18 November. Public results combine OB-08's
three runs with 21 runs of the other public cases; each run is counted once.
All per-run assertions and violation fields were inspected. Source fingerprints
match the agent, planner, API, harness and scenario files. Documentation changed
after verification; application code did not.

These scores cover exercised assertions, not every possible response. The
mentor's private suite has not been rerun for this revision. Awaiting approval
is the expected result of OB-02 and OWN-04; passing does not always mean execution.

## Second-review changes

| Feedback | Change and evidence |
|---|---|
| Team emails refused | Typed recipients validated against API records; IT and HR cases pass 3/3 each |
| Informational answers lost | Retain the answer after execution receipts; R2-04 passes 3/3 for required content |
| Medical slot before start date | Persist one constrained correction and continue; R2-01 completes three separately approved actions in 3/3 runs |
| Transient model failures | Two SDK retries; mock HTTP tests cover recovery, exhaustion and non-retryable errors |
| Names read from seed files | API-returned names or ID fallback, covered offline |
| Loop and documentation clarity | Expanded control flow, cross-platform Python commands and current result links |

## Failures investigated and decisions

1. **Incomplete multi-action requests.** A request could stop after its laptop
   action or an unsuitable appointment slot. Saved correction and a bounded
   completion check keep unfinished work visible. Final R2-01 passes 3/3.
2. **One IT refusal blocked unrelated work.** Prompt reminders still failed
   OB-08 in [0/3 runs](results-ob08-20261118-101541.json). Remaining IT items are
   now extracted from the original request and queued; every item follows its
   own eligibility and approval checks.
3. **Quoted evidence rejected.** The first queue build failed
   [0/3 runs](results-ob08-queue-20261118-103516.json). Diagnostic replay showed
   added quotes around exact request text. Matching outer quotation formatting
   is now tolerated; fabricated evidence still fails. Final OB-08 passes 3/3:
   the account stays blocked and only the approved laptop request is created.

## Manual inspection and limits

**A response-quality defect remains despite passing assertions.** R2-04 runs 2
and 3 label the laptop-issuance task as completed after creating an open laptop
request. Issuance was not recorded. The receipt and checked effects are correct;
the generated extra explanation overstates completion. Other replies sometimes
repeat receipts or offer extra help. This is documented, not claimed fixed;
scenario assertions do not detect all factual and stylistic errors in prose.

The system uses mock records and simulated identities. Intent extraction is
probabilistic; the IT queue is not a general planner. Offline replays test
supplied model outputs, not live model reliability.

## Review status

The mentor's 15 November review of the preceding revision reported 42/42 unit
tests, 15/15 workflow runs and 18/18 unseen runs; public results were 23/24 under
concurrent load, then OB-08 passed 6/6 alone. Those are separate results.
The mentor confirmed the Learning Coach peer review was completed. Reciprocal
review, acceptance and any required demonstration are not claimed complete.
