# ReviewLens: Semantic Product Search Engine

Semantic search over Amazon product reviews using Word2Vec embeddings (Mikolov et al., 2013).
A shopper describes what they need in plain words; ReviewLens returns the top-K products whose
reviews mean the same thing, and shows the review sentence that explains each match.

- **Data:** Amazon Reviews 2023 (McAuley Lab) — All Beauty, Appliances, Video Games
- **Model:** Word2Vec (Gensim), SIF-weighted product vectors, BM25 keyword baseline
- **App:** FastAPI backend + React (Vite, Tailwind) frontend
- **Evaluation:** Recall@10 and MRR on a labeled query set

## Status by month

| Month | Scope | State |
|---|---|---|
| 1 · Foundations | Dataset download and ingest, data report, FastAPI + Vite/React scaffold, mint UI theme, baseline pipeline (BM25 + first Word2Vec), search/results/product pages | Done |
| 2 · Model, API, evaluation | Labeled queries (human-reviewed), Recall@10 and MRR, Word2Vec tuning, joint vs per-category models, accounts + history + saved products, dashboard, compare and explorer pages | Done |
| 3 · Integration and delivery | SBERT comparison (done), About page and polish (done), final test evaluation (done), Render deployment config (done, see [docs/DEPLOY.md](docs/DEPLOY.md)), documentation, demo script and slides (kept outside the repository) | Done |

## Final results (held-out test split, 72 queries, run once)

| System | Recall@10 | MRR | Relevant result at #1 |
|---|---:|---:|---:|
| BM25 keyword baseline | **0.162** | 0.887 | 58 / 72 |
| **Word2Vec (tuned: skip-gram w8, title ×8 + reviews ×0.25)** | 0.135 | **0.905** | **61 / 72** |
| Sentence-BERT `all-MiniLM-L6-v2` (stretch goal) | 0.144 | 0.863 | 56 / 72 |

MRR differences are not statistically significant (paired bootstrap, p > 0.25); BM25's Recall@10 advantage is
(p ≈ 0.007), which partly reflects title-based relevance labels. Best possible Recall@10: 0.216.
Full experiment log, dev results and significance tests: [docs/experiments.md](docs/experiments.md).

## Architecture

```mermaid
flowchart TB
  HF[("Amazon Reviews 2023<br/>All Beauty · Appliances · Video Games<br/>4.9 GB raw JSONL")]

  subgraph OFF["Offline pipeline · backend/pipeline"]
    ING["ingest<br/>Parquet, 2.70M training reviews"] --> COR["build_corpus<br/>116M tokens, 15,598 phrases"]
    COR --> W2V["train_w2v<br/>skip-gram, 200 d, window 8"]
    W2V --> IDX["build_index<br/>SIF product vectors + BM25"]
  end

  subgraph ART["Artifacts · backend/artifacts"]
    VEC[("126,599 product vectors<br/>91,282 word vectors<br/>BM25 · reviews · SBERT")]
  end

  subgraph API["FastAPI backend · backend/app"]
    S["Search service<br/>query → SIF vector → one matrix product → top-K + snippet"]
    E["Evaluation service<br/>Recall@10 · MRR on 150 labeled queries"]
    DB[("SQLite<br/>users · history · saved")]
  end

  UI["React app · frontend<br/>Search · Product · Compare · Dashboard · Explorer · Me"]

  HF --> ING
  IDX --> VEC
  VEC --> S
  VEC --> E
  UI -- "Axios → REST /api/*" --> API
```

**Request path:** the shopper's query is cleaned and tokenized exactly as in training, turned into one SIF-weighted
vector, and scored against every product with a single matrix product (a dot product equals cosine similarity because all
vectors have length 1). The filters apply, the top K are kept, and each result gets the review sentence closest to the
query. The median time is 13 ms on a laptop CPU.

## Project layout

```
backend/
  app/            FastAPI app: config, core (text, vectors, BM25, metrics), services/search.py, routers
  pipeline/       download → ingest → report → build_corpus → train_w2v → build_index → evaluate
  tests/          pytest suite; builds a tiny index from fake data, so it runs in seconds
  eval/           labeled query set (queries.jsonl), human overrides, frozen dev/test split
  artifacts/      models, indexes, evaluation and tuning results (generated, not in git)
frontend/         React app (src/pages, src/components, src/api/client.js)
docs/             experiments log (experiments.md), data report (data_report.md), deployment guide (DEPLOY.md)
```

## Setup

Requirements: Python 3.12, Node.js 24 LTS (pinned in `.nvmrc`; any Node ≥ 18.18 works with Vite 5), about 15 GB of free disk space.

```bash
nvm use               # switches to the Node version in .nvmrc (24)
make setup            # backend venv + pip install, frontend npm install
```

Configuration lives in environment files, not in code:

| File | Purpose |
|---|---|
| `backend/.env.example` | Copy to `backend/.env`; `RL_`-prefixed settings (paths, CORS origins, log level) |
| `frontend/.env.development` | Dev defaults: `VITE_API_URL` empty (Vite proxies `/api`), `VITE_DEV_PROXY_TARGET` |
| `frontend/.env.example` | Template for `.env.local` / production builds (`VITE_API_URL=https://…`) |

## Build the search index

```bash
make download         # ~4.9 GB, resumable
make data             # ingest → report → corpus → train → index
```

Each step can also be run on its own (`make ingest`, `make train`, …). Options, for example
`python -m pipeline.train_w2v --sg 0 --window 8 --name cbow_w8`, are listed with `--help`.

## Accounts and demo users

Searching works without an account. Signed-in users get search history and saved products;
analyst accounts can re-run the dev evaluation from the dashboard.

```bash
cp backend/.env.example backend/.env      # then set RL_JWT_SECRET and RL_DEMO_PASSWORD
cd backend && .venv/bin/python -m app.seed  # creates shopper@reviewlens.demo and analyst@reviewlens.demo
```

## Run

```bash
make dev-backend      # http://localhost:8000  (API docs at /docs)
make dev-frontend     # http://localhost:5173
```

## Test

```bash
make test
```

## Reproducing the results

These steps rebuild everything from the raw data and reproduce the final table above. Times were measured on a 12-core laptop
with 18 GB RAM.

**1. Set up** (once).

```bash
nvm use
make setup
cp backend/.env.example backend/.env    # set RL_JWT_SECRET and RL_DEMO_PASSWORD
```

**2. Download and build** (about 15 GB disk).

| Step | Command | What it produces | Time |
|---|---|---|---|
| Download | `make download` | 4.9 GB of raw JSONL in `backend/data/raw` | depends on network |
| Ingest | `make ingest` | Parquet per category; 2.70M training reviews (max 1M per category) | a few minutes |
| Data report | `make report` | `docs/data_report.md` | under a minute |
| Corpus | `make corpus` | 116M tokens, 15,598 phrases | ~3 min |
| Train | `make train` | `artifacts/models/sg_w8` (skip-gram, 200d, window 8, seed 42) | ~17 min |
| Index | `make index` | `artifacts/index/default`: product vectors, BM25, review store | several minutes |
| Sentence-BERT (optional) | `make sbert` | MiniLM vectors added to the index | ~45 min on CPU |

`make data` runs ingest → index in one go. Sentence-BERT needs the extra packages first:

```bash
backend/.venv/bin/pip install -r backend/requirements-sbert.txt
```

**3. Evaluate on the dev split** (tuning data).

```bash
make eval
```

To include Sentence-BERT:

```bash
cd backend && .venv/bin/python -m pipeline.evaluate --split dev --models bm25 w2v sbert
```

**4. Final test run.** The held-out split is locked behind `--final`. It was run exactly once for the reported results;
re-running it only checks reproducibility and must never be used to make choices.

```bash
cd backend && .venv/bin/python -m pipeline.evaluate --split test --final --models bm25 w2v sbert
```

The script prints the results table and `label version 14114828a753`. That is the checksum of `eval/queries.jsonl`. If it
differs, the labels have changed and the numbers are not comparable. The original run is saved in
`backend/artifacts/eval/default_test_20261130_212847.json`.

**About the labels.** `backend/eval/queries.jsonl` is the frozen labeled set: queries, judged pools, rule labels and the 274
human overrides from `label_overrides.csv`. You do **not** need `make labels` to reproduce the results. Running it re-pools
candidates from the current indexes (pools only ever grow) and re-applies the rules and overrides, which changes the label
version.

**Expected variation.** Word2Vec trains with several worker threads, so a retrained model is not bit-identical even with
seed 42. Expect small differences in the third decimal place. The full evaluation should be identical when run against the
same artifacts.

**5. Optional experiments** (dev split only):

| Command | What it does |
|---|---|
| `make tune` | Grid over product-vector weights (title, features + description, reviews); add `--models default cbow_w5 sg_w3` to compare Word2Vec variants. Results go to `backend/artifacts/tuning/` |
| `python -m pipeline.train_w2v --name cbow_w5 --sg 0 --window 5` | Train a variant (also `sg_w3`, `sg_d100`, `sg_d300`) |
| `python -m pipeline.percategory` | Joint model vs three per-category models (train `percat_*` models first; see docs/experiments.md) |

Everything above is written up, with significance tests, in [docs/experiments.md](docs/experiments.md).

**6. Deploy.** The free Render tier (512 MB) uses a smaller "lite" index:

```bash
make lite
```

This builds `deploy/reviewlens-artifacts.tar.gz`. Upload and service setup are in [docs/DEPLOY.md](docs/DEPLOY.md).

## How search works

1. Reviews are cleaned, tokenized (negations kept) and common phrases are joined (`white_cast`).
2. Word2Vec learns a vector for every word from about 2.7M reviews (at most 1M per category).
3. Each product (title, features, description, top reviews) becomes one SIF-weighted average
   of its word vectors; the shared common component is removed and vectors are normalized.
4. A query goes through the same steps; products are ranked by cosine similarity.
5. The most similar review sentence is returned as a snippet, with related words highlighted.

## References

- Mikolov et al. (2013). Efficient Estimation of Word Representations in Vector Space. arXiv:1301.3781
- Hou et al. (2024). Bridging Language and Items for Retrieval and Recommendation. arXiv:2403.03952
- Arora, Liang & Ma (2017). A Simple but Tough-to-Beat Baseline for Sentence Embeddings. ICLR
