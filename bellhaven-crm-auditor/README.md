# Bellhaven CRM Ownership Auditor

A local, approval-gated pipeline for reconciling Bellhaven Senior Living's public community directory with the CRM sandbox.

## Safety model

- `python pipeline.py` is read-only with respect to the CRM. It scrapes the directory, fetches CRM accounts, computes evidence-backed proposals, and persists them in SQLite.
- `streamlit run app.py` opens the review queue. A reviewer must explicitly approve an item before a CRM write is attempted.
- Approvals/rejections are persisted by deterministic proposal fingerprint. Decided proposals are not re-created on subsequent runs.
- CRM writes are verified with a follow-up GET when the API supports it.
- For a re-parent operation, the billing SOP is enforced: if `lifetime_revenue > 0` **and** `outstanding_ar > 0`, the old record is not re-parented. A new facility record is created under the target parent, then the old record's `chow_current_account` is set to the new record ID.
- No delete/merge operations are used.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Put the sandbox token in `.env` as `CRM_API_TOKEN`. Do not commit `.env` or paste the token into source code.

## Discover the API schema

The API is intentionally treated as the source of truth. The client first reads `/openapi.json` (or `/api/v1/openapi.json`) when available and uses conventional `/accounts` endpoints otherwise. If the sandbox uses different paths or payload names, inspect `/api/docs` and update `crm_client.py` before approving writes.

## Run

```bash
python pipeline.py
streamlit run app.py
```

The pipeline writes `communities.json`, `crm_accounts.json`, and `review_queue.sqlite3` locally. These contain sandbox records; keep them private.

## Matching and classification

- Exact normalized name: high confidence.
- Exact address / ZIP: high confidence even when the public name differs.
- Fuzzy name similarity is a candidate signal, not sufficient alone for an automatic write.
- Ambiguous candidates are marked `Needs Review`.
- Website locations with no CRM candidate become `create_account` proposals.
- Active CRM child accounts under Bellhaven absent from the website become `mark_inactive` proposals, never automatic deletes.
- Parent account resolution uses the CRM's Bellhaven account and `parent_id` relationships; verify the selected parent ID before approving any create or re-parent operation.

Proposal evidence includes website URL, community name/address/care offerings, candidate CRM fields, score, and rationale.

## Daily schedule

`.github/workflows/daily-audit.yml` runs a read-only pipeline daily and uploads audit artifacts. It restores/saves the SQLite review ledger using GitHub Actions cache (best-effort persistence). It does not approve or write changes. Add `CRM_API_BASE` and `CRM_API_TOKEN` as repository Actions secrets only if you want scheduled runs.

## Demo checklist (~2 minutes)

1. Show dashboard totals and explain directory pagination.
2. Open a high-confidence match and show website + CRM evidence.
3. Open a correction or missing-record proposal and explain the action.
4. Approve a safe proposal and reject one lacking sufficient evidence.
5. Refresh the CRM browser to verify a changed account.
6. Explain the CHOW guardrail and SQLite decision ledger.

## Important limitation

This is a starter implementation. Python syntax was checked, but the pipeline has not been run against the private sandbox. The scraper, account pagination, parent resolution, and API payload/endpoint assumptions must be validated against the live site/API before any approvals. A CHOW operation can also need manual recovery if account creation succeeds but linking the old account fails; inspect the CRM before retrying such a proposal. Do not claim a CRM change succeeded unless the app reports success and you verify it in the CRM browser.
