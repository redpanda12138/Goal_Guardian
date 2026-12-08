# GoalGuardian Admin

Independent Vue 3 administrator interface for the GoalGuardian backend. It covers sign-in, overview, feedback handling, administrator accounts, draft knowledge review, and the audit log. Chinese and English are available in the header.

Run `npm install` and `npm run dev`. The development server forwards `/api/v1/admin` requests to `http://127.0.0.1:8000`. For a separate production API origin, set `VITE_API_BASE` to the origin (without `/api/v1`) at build time. The backend must have run `python -m scripts.migrate_admin_foundation` and `python -m scripts.migrate_rag_documents`, and an initial administrator must have been created with `python -m scripts.create_initial_admin`.

The knowledge page imports `.md` files into versioned drafts. A different administrator must approve each version. Approval does not publish content to live retrieval; indexing and publication are separate follow-up stages.

Admin tokens are held in session storage and sent only in the `X-Token` header. The UI never grants administrator privileges; the backend checks the database on every request.
