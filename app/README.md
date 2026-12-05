# Airbnb NYC Streamlit app

One Streamlit app with three pages, opened from the navigation bar at the top:

| Page | File | Owner | Data it needs |
|---|---|---|---|
| Market dashboard (home page) | `app/app.py` | Aibar | MySQL `airbnb_dw`: `agg_listing_summary`, `agg_location_month`, `agg_peer_benchmark`, `dim_location`, `dim_property` |
| Review chatbot | `app/review_chatbot.py` + `rag/` | Bowen | ChromaDB review index in `data/chroma_db/` (built by `rag/build_index.py`) |
| Housing market | `app/housing_market.py` | Bowen | Zillow CSVs prepared by `scripts/prepare_zillow.py` (or the warehouse with `HOUSING_SOURCE=mysql`) |

`app/streamlit_app.py` is the entry point. Each page loads its own data, so a missing source only
affects that page (for example, no MySQL means the dashboard shows its connection message while the
chatbot and housing pages still work). `app/app.py` still runs on its own.

## Run locally

Commands are from the repository root. They work on macOS, Linux and Windows (PowerShell);
Windows differences are noted.

### 1. Python environment

Python 3.10 to 3.12.

```
conda create -n airbnb_app python=3.11 -y
conda activate airbnb_app
python -m pip install -r app/requirements.txt -r rag/requirements.txt
```

### 2. Settings: `.env`

Copy `.env.example` to `.env` **at the repository root** (exact name `.env`). On Windows:
`Copy-Item .env.example .env`. Fill in the MySQL settings. Do not commit or share `.env`.

| Variable | Needed for | Example |
|---|---|---|
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DW_DB` | market dashboard; housing page with `HOUSING_SOURCE=mysql` | `localhost`, `3306`, a read-only user, ..., `airbnb_dw` |
| `HOUSING_SOURCE` | housing page | `csv` (default) or `mysql` |
| `CHROMA_DIR` | chatbot | `data/chroma_db` (default) |
| `ANTHROPIC_API_KEY` (and optionally `ANTHROPIC_MODEL`) | chatbot written answers, option 1 | your own key |
| `LLM_PROVIDER=bedrock` and `BEDROCK_MODEL_ID` | chatbot written answers, option 2 (AWS credentials, no key) | a Bedrock model id your account can use |

With neither LLM option the chatbot still retrieves and shows the most relevant reviews, and the
page says that it is in retrieval-only mode.

### 3. Data

**Market dashboard: the MySQL warehouse.** Import Jack's `airbnb_dw_2026-09-14.sql` (shared Google
Drive folder, see the main README) with MySQL Workbench **Server > Data Import** (Import from
Self-Contained File), or `mysql -u root -p < airbnb_dw_2026-09-14.sql`. It creates its own
`airbnb_dw` schema. The dump omits the large `fact_listing_day`, which the dashboard does not need.
Prefer a separate read-only database user for the app:

```sql
CREATE USER 'airbnb_app'@'localhost' IDENTIFIED BY '<choose a password>';
GRANT SELECT ON airbnb_dw.* TO 'airbnb_app'@'localhost';
```

**Review chatbot: the review index.** Download `reviews.csv.gz` and `listings.csv.gz` from Inside
Airbnb into `data/raw/` (`python scripts/download_data.py`, or the links in the main README), then:

```
python rag/build_index.py --since 2024-01-01 --per-listing 5 --min-words 10
```

This reads the raw files directly, so Spark is not needed (if the ETL's `data/processed/staging/`
Parquet exists, it is used instead). It embeds about 45,000 reviews into `data/chroma_db/`; the first
run downloads the embedding model (about 80 MB). It took 16 minutes on a 2-vCPU server, with
`RAG_MAX_TOKENS=128` in `.env`. Leave out the three options for the full default set (about 150,000
reviews, roughly three times as long). A quick test: `python rag/build_index.py --limit 2000`.
An interrupted build resumes where it stopped. Check it from the command line:

```
python rag/ask.py "What do guests say about noise?" --borough Brooklyn
```

**Housing page: the Zillow files.** Put the three Zillow metro CSVs in `data/raw/zillow/` (see
`docs/housing_market.md`), then `python scripts/prepare_zillow.py`.

### 4. Start

```
python -m streamlit run app/streamlit_app.py
```

Open http://localhost:8501. The dashboard is the home page; the chatbot is at `/reviews` and the
housing page at `/housing`. The dashboard alone: `python -m streamlit run app/app.py`.

### 5. Check it works

- **Dashboard:** the four KPIs, all-borough views, a Manhattan-only / entire-home filter, and
  `Reset filters`.
- **Chatbot:** the "Answer mode" line under the banner says which mode is active. Ask an example
  question with a borough filter: every source should be in that borough, and with an LLM configured
  the answer cites sources as [1], [2] that match the list below it.
- **Housing page:** the map and the city comparison.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Dashboard: "Unable to connect to the Airbnb MySQL warehouse" | MySQL is not running, `.env` is missing or misnamed (`.env`, at the repository root), or the settings are wrong. `MYSQL_HOST=localhost` works only when MySQL runs on the same machine. |
| Dashboard: "Warehouse aggregate tables are empty" | The import did not finish. Re-import the dump and check `SELECT COUNT(*) FROM agg_listing_summary` (29,918 for the 2026-09-14 scrape). |
| `cryptography package is required for sha256_password or caching_sha2_password` | MySQL 8 login method; `python -m pip install cryptography` (it is in `app/requirements.txt`). |
| Chatbot: "The review index is not available" | `data/chroma_db/` does not exist or `CHROMA_DIR` points elsewhere. Run `rag/build_index.py`. |
| Chatbot: "Answer mode: retrieval only" | No LLM configured. Set `ANTHROPIC_API_KEY` or `LLM_PROVIDER=bedrock` + `BEDROCK_MODEL_ID` in `.env` and restart Streamlit. |
| Chatbot: "The ... call failed (AuthenticationError)" | The key is wrong or expired. For Bedrock: `AccessDeniedException` means the account or role cannot use that model. |
| `build_index.py` is very slow | CPU-bound. Use `--since 2024-01-01 --per-listing 5` and `RAG_MAX_TOKENS=128`, or `--limit` for a test. |
| Embedding model download fails | The first run needs internet access to `chroma-onnx-models.s3.amazonaws.com`. |
| Housing page: `metro_month.csv not found` | Run `python scripts/prepare_zillow.py`. |
| Port 8501 in use | `python -m streamlit run app/streamlit_app.py --server.port 8502` |
| Windows: `streamlit` not found | Use `python -m streamlit ...` inside the activated environment. |

## Design and interpretation (market dashboard)

- Price chart: 12 largest (by listings) neighbourhood × room-type peer groups, displaying their median listing prices, **not** calendar-daily price or an overall neighbourhood price.
- Availability: aggregate share of calendar nights marked available, **not** occupancy or booked nights. The comparison automatically switches to room type when only one borough is selected.
- Ratings: mean rating among reviewed listings with a non-null rating.
- Snapshot: New York City Inside Airbnb data dated September 14, 2026. Calendar does not contain daily price. Around 35% of listings lack a usable price.

## Group integration

- `app/app.py` is Aibar's dashboard, unchanged except that the bottom "Guest-review AI assistant ·
  awaiting team integration" placeholder was removed: the real chatbot is now its own page.
- The entry point adds the top navigation, the shared theme (`.streamlit/config.toml`, teal primary
  colour) and the review and housing pages, which reuse the dashboard's fonts, banner and section
  style (`app/theme.py`).
- On AWS the app gets its warehouse connection from Secrets Manager at start-up (`deploy/README.md`);
  no credentials are checked in or stored in files on the server.
