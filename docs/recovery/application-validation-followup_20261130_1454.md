# Application validation follow-up

Date: 2026-11-30 (Asia/Singapore). Application only; no dissertation edits or synchronization.

## Current result

The 123 frontend diagnostics recorded in `application-hardening-followup_20261129_0317.md` are resolved. Full `npm run type-check` now exits 0. Strict compiler settings are unchanged, with no diagnostic suppression or exclusion of application files.

Repairs include typed component/popup/audio/recorder references, unmounted-component and missing-route guards, response models for legacy topic and speech pages, platform-specific popup initialization, and fingerprint library declarations. The unused exposed hint function called a nonexistent function and had no callers; it was removed. The active chat text-shadow setting remains intact.

## Real functionality gap found and repaired

Custom-topic inputs previously displayed placeholders without binding user edits. The frontend referenced missing API methods; the backend constructed an account-topic object but never inserted or committed it. The proposed chat URL carried a literal identifier, and the chat page has no custom-topic-to-session implementation.

Inputs now bind and trim user edits; the existing authenticated custom-topic routes are connected. Saving persists the owner/creator and record in the database. The page shows saved topics, blocks duplicate in-flight saves, rejects blank input and reports failures. It stays on the saved list instead of navigating to an invalid session. The page explicitly states that starting a conversation from a custom topic is not implemented.

## Verification

- Full frontend type check: PASS, exit 0.
- Frontend unit command: 33 passed (29 existing plus 4 custom-topic regressions).
- H5 production build: PASS; existing Sass deprecation warnings remain. Output was written to a new directory under local `tmp/`.
- Main backend suite: 201 passed, 1 skipped, no expected failures. The skip requires a dedicated PostgreSQL recovery database.
- New persistence regression first failed against the original service. It passes after the fix and verifies survival across database-session closure, correct ownership, language normalization and isolation from another account.
- Code/diff review: no whitespace errors; no dissertation or raw evidence files selected for this change.

Reproducible main backend command (PowerShell, from `talkieai-server`):

```powershell
$env:PYTHONUTF8 = '1'
& .venv-adaptive-tests/Scripts/python.exe -m pytest tests --ignore=tests/oa_phase1 -q
```

OA graph tests have a separate runtime and Pydantic version. Initial attempts to combine suites or dependency paths failed during collection; these were environment failures, not green validation. The passing main-backend command above keeps the suites separate. OA's previously recorded 146 passing cases were not rerun in this increment, which does not change OA code. Existing virtual environments were reused; this is not a fresh-install/dependency-lock validation.

## Branch relationship

```text
GitHub main: bc9b4b6 (v1.0.4)
  └─ codex/adaptive-rag-production: 66302ca (5 application commits ahead)
       └─ codex/app-recovery-20261129
            ├─ e50d3e1 mobile/application recovery
            ├─ 7f0c016 recovery evidence and plan
            ├─ e678ed5 legacy routing failure handling
            ├─ 6268c65 core frontend type fixes
            ├─ c74ce38 backup/debt documentation
            └─ this follow-up: full frontend checks and custom-topic persistence

Separate local archive: codex/archive-coach-phase1-20261129 → f2942ed
```

The archive branch is retained locally and is not part of the PR. PR #6 targets main and remains a draft. Pushing the recovery branch does not update main or deploy the application.

## Still open

1. Closed server: database, uploaded assets and any changes never copied or pushed remain unverified/unrecovered.
2. Native-device and live end-to-end checks remain pending; no server was started or deployment made.
3. Client versionName is 1.0.5, but versionCode remains 100 and needs release review.
4. Custom-topic conversations remain unimplemented; this increment delivers saving/viewing only. The topic-completion image download and voice actions still explicitly say they are under development.
5. The admin/hybrid-RAG document is a plan, not a completed implementation.
6. The verified evidence archive is on the same disk. An independent trusted backup is still needed.

The old diagnostic inventory is retained as historical evidence, not as the current type-check status.
