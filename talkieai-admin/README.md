# GoalGuardian Admin

Independent Vue 3 administrator interface for the GoalGuardian backend. It covers sign-in, overview, feedback handling, administrator accounts, reviewed knowledge, indexing, publication, retrieval tests, and the audit log. Chinese and English are available in the header.

For local UI development, run `npm install` and `npm run dev`. The development server forwards `/api/v1/admin` requests to `http://127.0.0.1:8000`. For a separate production API origin, set `VITE_API_BASE` to the origin (without `/api/v1`) at build time.

For the production Compose stack, create the private `talkieai-server/.env.production` from `.env.production.example`. Configure a PostgreSQL database with the `vector` extension, a valid Zhipu embedding key, and a unique random `RAG_SERVICE_TOKEN` of at least 32 characters. Start the stack with `docker compose -f docker-compose.prod.yml --profile rag up -d --build`. The admin page is available at `http://127.0.0.1:8099` by default; the knowledge worker profile applies the additive RAG migrations before processing jobs. Run `docker compose -f docker-compose.prod.yml exec backend python -m scripts.migrate_admin_foundation`, then `docker compose -f docker-compose.prod.yml exec backend python -m scripts.create_initial_admin` to create the first administrator interactively. The private environment file and credentials must remain outside Git.

The knowledge page imports `.md` files into versioned drafts. A different administrator must approve each version. Then start indexing, refresh the job until it succeeds, publish the staged version, and use the retrieval test to inspect current results. Publishing a new version supersedes the old one without removing its record. GRA uses only the current published version in the production Compose configuration. If the embedding or internal retrieval service is unavailable, conversation retrieval degrades to available lexical results or no retrieved context.

The admin UI build and targeted backend tests pass locally. A real container build, PostgreSQL/pgvector migration, and end-to-end indexing remain to be verified in an environment with a working Docker daemon and database.

Admin tokens are held in session storage and sent only in the `X-Token` header. The UI never grants administrator privileges; the backend checks the database on every request.
