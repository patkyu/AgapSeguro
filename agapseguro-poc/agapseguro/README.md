# AgapSeguro — Proof of Concept

Parametric flood micro-insurance PoC: sensor readings automatically trigger
payouts, with an AI similarity search handling the ambiguous cases.

**Principles demonstrated (3 of the required 2 minimum):**
1. **Polyglot Persistence** — PostgreSQL (policies, payouts, audit log) + Redis (fast "current reading" cache)
2. **API Integration** — FastAPI endpoints tying the stores together
3. **AI Component** — pgvector similarity search over historical labeled events

---

## Prerequisites

Install these once, on your host machine:

- **Docker Desktop** (includes Docker Compose) — https://www.docker.com/products/docker-desktop/
- That's it. Python does NOT need to be installed on your host for the core
  system — it all runs inside containers. You only need a host Python if you
  want to run `simulate_flood.py` for your demo video (see Step 5).

Verify Docker is installed:
```bash
docker --version
docker compose version
```

---

## Step 1: Get the project files

Unzip the project folder anywhere on your computer, then open a terminal
inside it:
```bash
cd agapseguro
```

You should see:
```
agapseguro/
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── init-db/
│   └── 01-enable-pgvector.sql
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── models.py
│   ├── database.py
│   ├── embeddings.py
│   ├── schemas.py
│   └── seed.py
├── simulate_flood.py
└── README.md
```

## Step 2: Build and start everything

```bash
docker compose up --build
```

Leave this terminal open — it streams logs from all three containers
(Postgres, Redis, and the API). First run takes a minute or two while
Docker downloads images and installs Python dependencies. You'll know
it's ready when you see the FastAPI startup log ending in something like:
```
Application startup complete.
```

**Open a second terminal** for the remaining steps — leave the first one
running so you can watch logs during your demo.

## Step 3: Confirm it's running

```bash
curl http://localhost:8000/health
```
Expected: `{"status":"ok"}`

You can also open **http://localhost:8000/docs** in a browser — FastAPI
auto-generates an interactive API explorer where you can call every
endpoint by hand. This is useful for screenshots.

## Step 4: Seed sample data

This creates 3 sample policies and 6 historical labeled flood events
(with embeddings) that the AI similarity search will compare against:

```bash
docker compose exec api python -m app.seed
```

Expected output:
```
Seeded 3 policies.
Seeded 6 historical events.
```

Check it worked:
```bash
curl http://localhost:8000/api/policies
```

## Step 5: Run the end-to-end demo

**Option A — automated script (recommended for your demo video):**

On your host machine (not inside Docker):
```bash
pip install requests
python simulate_flood.py
```

This feeds in a rising water-level series for one barangay and prints
each step: readings being ingested, the trigger evaluation firing, and
finally the resulting payout + audit trail. Screen-record this for your
3-5 minute PoC video.

**Option B — manual, step by step (good for screenshots):**

```bash
# 1. Ingest a low reading (nothing should trigger)
curl -X POST http://localhost:8000/api/ingest-reading \
  -H "Content-Type: application/json" \
  -d '{"barangay": "Brgy. Malanday", "water_level_cm": 40, "rainfall_mm": 5}'

# 2. Ingest a reading in the ambiguous zone (90-149cm)
curl -X POST http://localhost:8000/api/ingest-reading \
  -H "Content-Type: application/json" \
  -d '{"barangay": "Brgy. Malanday", "water_level_cm": 110, "rainfall_mm": 30}'

# 3. Evaluate the trigger -- this runs the pgvector similarity search
curl -X POST http://localhost:8000/api/evaluate-trigger \
  -H "Content-Type: application/json" \
  -d '{"barangay": "Brgy. Malanday", "event_description": "Prolonged rainfall over several hours, water level creeping up steadily in low-lying streets"}'

# 4. Ingest a reading that crosses the hard threshold (150cm+)
curl -X POST http://localhost:8000/api/ingest-reading \
  -H "Content-Type: application/json" \
  -d '{"barangay": "Brgy. Malanday", "water_level_cm": 160, "rainfall_mm": 40}'

curl -X POST http://localhost:8000/api/evaluate-trigger \
  -H "Content-Type: application/json" \
  -d '{"barangay": "Brgy. Malanday"}'

# 5. See the resulting payouts
curl http://localhost:8000/api/payouts

# 6. See the immutable audit trail
curl http://localhost:8000/api/audit-log
```

## Step 6: Screenshot the data in each store (for your report evidence)

**PostgreSQL** (policies, payouts, audit log):
```bash
docker compose exec postgres psql -U agap -d agapseguro -c "SELECT * FROM policies;"
docker compose exec postgres psql -U agap -d agapseguro -c "SELECT * FROM payouts;"
docker compose exec postgres psql -U agap -d agapseguro -c "SELECT * FROM audit_log ORDER BY created_at DESC LIMIT 10;"
docker compose exec postgres psql -U agap -d agapseguro -c "SELECT id, description, severity_tier FROM historical_events;"
```

**Redis** (the cached "current reading"):
```bash
docker compose exec redis redis-cli GET "latest_water_level:Brgy. Malanday"
```

Take screenshots of these terminal outputs — this is your "screenshots of
data in each database" evidence requirement.

## Step 7: Record your demo video (3-5 minutes)

Suggested structure:
1. `docker compose up` running, both containers healthy (~15 sec)
2. Run `simulate_flood.py` live, narrating each reading as it's ingested
3. Point out the moment it enters the "ambiguous zone" and the similarity
   search picks a historical match
4. Show the final payout being auto-created with zero manual claim filed
5. Show the audit log proving the decision is traceable
6. Close with the PostgreSQL/Redis screenshots from Step 6

## Step 8: Shut everything down

```bash
docker compose down
```

Add `-v` to also wipe the database volume if you want a clean slate next
time (`docker compose down -v`).

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `port is already allocated` | Something else is using 5432/6379/8000. Stop it, or change the left-hand port number in `docker-compose.yml` (e.g. `"5433:5432"`) |
| `relation "policies" does not exist` | The API's `startup` event creates tables automatically — make sure the `api` container actually started after `postgres` was healthy. Check logs: `docker compose logs api` |
| pgvector similarity search errors | Confirm `init-db/01-enable-pgvector.sql` ran: `docker compose exec postgres psql -U agap -d agapseguro -c "\dx"` should list `vector` |
| Changes to `app/*.py` not showing up | The API container mounts `./app` and runs with `--reload`, so edits should hot-reload. If not, `docker compose restart api` |

## Notes for your report ("Lessons Learned" section)

- The embedding function (`app/embeddings.py`) uses a deterministic hashing
  trick instead of a real ML model (e.g. sentence-transformers), so the
  whole PoC runs offline with no API keys and no multi-GB model download.
  Document this substitution explicitly — you're validating the
  **architecture** (embed → store in pgvector → similarity search →
  decision), not embedding quality. A real deployment would swap in a
  proper embedding model behind the same interface.
- `WATER_LEVEL_TIER_2_CM` and `SIMILARITY_MATCH_THRESHOLD` in `app/main.py`
  are tunable constants — good to mention as configuration/governance
  considerations in your report.
