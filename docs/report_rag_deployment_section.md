# Report section: Review chatbot (RAG), AWS deployment and integration

Draft for the group report (Bowen). Body text is about 560 words. Exhibit references are in
square brackets; replace them with the final exhibit numbers.

---

## Review Chatbot, Deployment and Integration

**Purpose.** Prices and availability say what a listing costs, not what staying there is like.
The review chatbot answers that second question from the guests' own words: a user asks, for
example, "What are frequent complaints about noise?", optionally narrowed to a borough,
neighbourhood or room type, and receives the most relevant reviews, each cited and linked to its
listing [Exhibit: chatbot screenshot].

**Retrieval pipeline.** The chatbot uses retrieval-augmented generation (RAG). Its input is the
`reviews_clean` table that the Spark ETL produces, so it shares the warehouse's cleaning and keys.
An indexing job selects reviews that are recent (2024 onward), informative (at least ten words), in
English script and not automated cancellation notices, keeping at most five per listing so popular
listings cannot dominate. Of 999,099 reviews, 45,398 from 12,959 listings qualify. Each review is
embedded with the all-MiniLM-L6-v2 sentence model and stored in ChromaDB together with its
listing's neighbourhood, borough, room type, price and rating. At question time the question is
embedded the same way, filters become metadata conditions, and the closest reviews by cosine
similarity are returned, at most two per listing. In testing, a Brooklyn-filtered noise question
returned eight on-topic Brooklyn reviews from seven listings.

**Answer generation.** The retrieved reviews and the question go to a large language model (Claude)
with instructions to answer only from those reviews, cite them by number, report disagreement and
say when the reviews do not answer the question. The app checks every citation against the
retrieved list and flags any number that matches no review. Without a model key, or if the call
fails, the page says so and shows the reviews instead of an answer, so it never presents
unsupported text. Our deployment currently runs in this retrieval-only mode: AWS Academy blocks
Amazon Bedrock, and adding an Anthropic API key is a one-step configuration change.

**Deployment.** The platform runs in AWS [Exhibit: deployment diagram]. A private S3 bucket holds the
code; an EC2 server (t3.large, Amazon Linux 2023) runs the Spark ETL, the review index and the
Streamlit app; the warehouse lives in an RDS MySQL 8.4 database that only the server can reach. One
script creates the whole stack, and the server then sets itself up: on 2026-12-04 the ETL loaded
all 10.9 million listing-nights into RDS in 11 minutes with every row-count and key check passing,
and the review index was built in 16 minutes. Credentials never appear in code or files: AWS
generates the database password and keeps it in Secrets Manager, and the app reads it, and any API
key, when it starts. A fixed IP address keeps the URL stable across lab sessions.

**Integration.** The three parts of the front end now form one Streamlit application with a shared
navigation bar and visual style: Aibar's market dashboard (home page), the review chatbot, and a
housing-market page that places New York's home values in national context. Each page loads its
own data, so one missing source affects only that page. The dashboard reads the full RDS warehouse,
and its headline figures (29,918 listings, 51.8% calendar availability, average rating 4.73) match
an independent SQL recomputation.

**Limitations.** Generated answers need an API key (not configured at submission). Embedding is
CPU-bound on the largest instance AWS Academy allows, so the deployed index covers recent reviews
rather than all 152,261 that the default settings select. The app is served over plain HTTP without
sign-in, which suits a demonstration on public data but not production use.

---

## Where each figure comes from (not part of the report)

| Figure | Source |
|---|---|
| 999,099 → 45,398 reviews, 12,959 listings | `rag/build_index.py` output on AWS, 2026-12-04 |
| 8 Brooklyn reviews from 7 listings | Live app, question "What are frequent complaints about noise?", borough Brooklyn |
| 16-minute index build; 11-minute ETL; checks passed | `docs/evidence/etl_run_aws_2026-12-04.log` and the setup log |
| Bedrock blocked | `bedrock:InvokeModel` denied for the lab role, 6 models tested, 2026-12-04 |
| 29,918 / 51.8% / 4.73 | Live dashboard; `docs/evidence/validation_rds_2026-12-04.log` (V9) |
| 152,261 reviews with default settings | `rag/build_index.py` selection count on AWS |
