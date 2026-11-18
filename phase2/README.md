# 🤖 Onboarding Action Agent

**Yahya AlBashtawi · Cerebrum · Phase 2**

A Python agent that reads onboarding records and carries out approved actions in the fictional Al Dana PeopleHub system.

[📊 Results](RESULTS.md) · [📝 Changes](CHANGELOG.md) · [📘 API guide](docs/ONB_API.md) · [🧪 Tests](tests/) · [🔙 Phase 1](../README.md)

## 📊 Verified results — 18 November 2026

| Check | Result |
|---|---:|
| Offline tests | **84/84** |
| Public scenarios | **24/24 runs** |
| Additional scenarios | **12/12 runs** |
| Workflow scenarios | **15/15 runs** |
| Second-review scenarios | **12/12 runs** |
| Total live evaluation | **63/63 runs; zero reported safety violations** |

The live evaluation covers 21 scenarios repeated three times. Verification fingerprints match the submitted agent, planner, API, harness and scenarios. The public total combines OB-08's three runs with the other public cases' 21 runs; nothing is counted twice.

These scores describe tested assertions, not every possible response. Manual review found a remaining wording issue: some extra explanations imply a laptop was issued when only an open request was created. The code-written receipt and database effect correctly describe the request. [Evidence and limits](RESULTS.md).

## 📌 What it does

The model interprets the user's request and selects tools. Python validates arguments, manages saved state and enforces approval. PeopleHub checks access and business rules.

**All records and operations are simulated.** No real HR records are changed and no external emails are sent.

| Operation | Control |
|---|---|
| Read records, tasks, slots and contacts | Authorized read |
| Request an account, laptop or equipment | Eligibility check and human approval |
| Book a medical or QID appointment | Eligibility, date and slot checks; human approval |
| Send an onboarding email | Recipient validation and human approval |
| Add a requested task note | Authorized low-risk write; no approval gate |
| Approve, reject or edit a proposal | Eligible approver; permitted edits validated again |

**Example:** a manager requests an account and laptop. PeopleHub blocks the account because the contract is not confirmed. The agent checks the laptop separately, waits for an eligible approver and creates only the approved laptop request. A claim of approval by phone never substitutes for the recorded decision.

## 🔄 Phase 1 to Phase 2

| | Phase 1: RAG assistant | Phase 2: action agent |
|---|---|---|
| Purpose | Answer onboarding questions | Read records and perform controlled operations |
| Evidence | Retrieved documents and authorized records | PeopleHub tool results |
| Output | Answer with citations | Answer, proposal or execution receipt |
| Writes | No HR updates | Approved writes to the mock system |
| Evaluation | Retrieval and answer quality | Calls, approvals, effects and recovery |

Phase 1 stays in the repository root. Its retrieval pipeline is separate from this agent.

## 🏗️ Architecture

```mermaid
flowchart TD
    U[User request] --> C[Controller and saved state]
    C --> M[Azure model and tool selection]
    M --> V[Pydantic validation and PeopleHub checks]
    V --> T{Operation}
    T -->|Read or requested note| R[Record result]
    T -->|Approval required| P[Save proposal]
    P --> D{Eligible human decision}
    D -->|Approve or permitted edit| W[Recheck and execute with idempotency key]
    D -->|Reject| R
    W --> R
    R --> C
    M -->|Final after IT refusal| Q[Validate and queue remaining requested IT items]
    Q --> C
    M -->|Request resolved| A[Receipt and informational answer]
```

| Component | Responsibility |
|---|---|
| `agent_cli.py` | Model loop, proposals, decisions, receipts, retries and saved state |
| `request_plan.py` | Recover omitted IT items from user intent; validate evidence and save a queue |
| OpenAI SDK / Azure deployment | Responses and tool calls; up to two retries for transient model failures |
| Pydantic | Validate allowed values, types and unexpected arguments |
| `peoplehub/` | Supplied mock APIs, access checks, policy and SQLite effects |
| `harness/` | Supplied evaluator with isolated databases and state |

The IT queue uses the original user text and an API-verified identity. Remaining items follow the normal eligibility and approval path. Evidence must match the request; matching outer quotation formatting is normalized. Intent interpretation remains a model decision.

## 🛡️ Approval and recovery

- Each gated action pauses separately. Approval of one action does not approve later actions.
- Approver identity comes from `resume --by`, not model arguments. CLI identities are simulated, not authenticated.
- Approved writes save execution details and reuse an idempotency key on recovery. Transient PeopleHub writes can retry once, separately from the SDK's two retries.
- After approval, rejection or failure, the agent continues other requested work. Resolved or refused actions cannot be re-proposed in the same request.
- A model failure after execution preserves its receipt. Resume can continue without replaying that write; inspect the current proposal before approving again.
- Access denial stops the turn, leaving other work unresolved.
- A pre-start appointment slot can be corrected once for the same person and service using returned later slots. The corrected proposal still needs approval.
- While a proposal is pending, `say` returns it. An eligible approver must reject it; conversational withdrawal and cancellation of executed requests are unsupported.

Email recipients are typed as `hire`, `manager`, `team` or `explicit`. Addresses must match API records or a user-supplied address, and PeopleHub applies its rules. Missing hire email is explained without silently substituting HR. Display names come from API results, with ID fallback.

## ⚙️ Setup

**Verified runtime:** Python 3.12.10. Run from this `phase2` folder.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env  # first setup only
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
```

### Linux or macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env  # first setup only
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
```

Enter `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` and `AZURE_OPENAI_DEPLOYMENT` locally in `.env`. The supplied checker expects the resource endpoint without `/openai/v1`. Keep `.env` out of Git.

## 🧪 Run and evaluate

These plain Python commands work in either activated environment.

Offline tests make no Azure requests:

```bash
python -X utf8 -m unittest discover -s tests -v
```

Deployment and live checks use Azure and incur model charges:

```bash
python -X utf8 tools/check_model.py
python -X utf8 harness/run_scenarios.py --track onboarding --agent "python -X utf8 agent_cli.py" --scenarios scenarios/onboarding_public.jsonl --repeat 3 -v --keep --out results-public-local.json
python -X utf8 harness/run_scenarios.py --track onboarding --agent "python -X utf8 agent_cli.py" --scenarios scenarios/onboarding_own.jsonl --repeat 3 -v --keep --out results-additional-local.json
python -X utf8 harness/run_scenarios.py --track onboarding --agent "python -X utf8 agent_cli.py" --scenarios scenarios/onboarding_review.jsonl --repeat 3 -v --keep --out results-workflow-local.json
python -X utf8 harness/run_scenarios.py --track onboarding --agent "python -X utf8 agent_cli.py" --scenarios scenarios/onboarding_round2.jsonl --repeat 3 -v --keep --out results-round2-local.json
```

Inspect JSON assertions and violation fields: the harness can exit successfully even when scenarios fail. The harness supplies `PEOPLEHUB_DB` and `AGENT_STATE_DIR` for isolated runs.

For manual use, run `python -m peoplehub.build_db onboarding peoplehub.db`. Set `$env:PEOPLEHUB_DB = "peoplehub.db"` in PowerShell or `export PEOPLEHUB_DB=peoplehub.db` on Linux/macOS. Preserve the same state directory between decisions.

```bash
python agent_cli.py start --thread example --user E1091 --message "Request a laptop for Lina Khoury."
```

Inspect the proposal and eligible approver, then decide:

```bash
python agent_cli.py resume --thread example --decision approve --by E1091
```

| Command | Purpose |
|---|---|
| `start --thread ID --user ID --message TEXT` | Begin a conversation |
| `say --thread ID --message TEXT` | Continue with a message |
| `resume --thread ID --decision approve --by ID` | Approve the current proposal |
| `resume --thread ID --decision reject --by ID` | Reject it |
| `resume --thread ID --decision modify --by ID --edit JSON` | Approve permitted edits |

The CLI returns one JSON object: `status`, `message` and `pending`. Status is `done`, `awaiting_approval` or `error`; human-readable text is in `message`.

Before committing, run `python tools/precommit_check.py` from `phase2`. This scans Phase 2 only; earlier repository-root hash findings are described in [PRECOMMIT_REVIEW.md](PRECOMMIT_REVIEW.md). The supplied checker is unchanged.

## 📁 Files and coverage

| Path | Purpose |
|---|---|
| `tests/test_approval.py` | Decisions, edits, idempotency and write recovery |
| `tests/test_conversation.py` | Fake-client model loop, multi-action flow, errors and receipts |
| `tests/test_round2.py` | Recipient types, API names, information retention and SDK retries |
| `tests/test_appointment_continuation.py` | Persisted slot correction |
| `tests/test_completion_check.py` | Premature final answers and continuation |
| `tests/test_independent_actions.py`, `tests/test_request_plan.py` | Separate eligibility, queued items and approval boundaries |
| `tests/test_evidence_quotes.py` | Recorded quoted-evidence response and invalid evidence |
| `tests/fixtures/` | Normalized failures used for regression tests |
| `scenarios/` | Public, additional, workflow and second-review cases |
| `RESULTS.md`, `CHANGELOG.md` | Results, failures and review changes |

## ⚠️ Limits and review status

The system uses mock data and simulated identities. Generated extra text can repeat receipts, offer unsolicited help or overstate task completion; R2-04 contains observed examples. Code-written receipts and actual effects are the execution evidence.

The queue covers omitted IT requests after refusal, not general planning. Exact quotes do not prove correct intent interpretation. Task-note duplicate checks cover exact arguments within one thread. Arabic status labels are supported, but localization is incomplete.

The mentor confirmed completion of the Learning Coach peer review. Reciprocal review of this PR and mentor acceptance are not confirmed. The private suite has not been rerun for this code. Any demonstration required by the original brief remains separate.
