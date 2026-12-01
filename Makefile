# ReviewLens — common commands. Run from the project root.
PY := .venv/bin/python

.PHONY: setup setup-backend setup-frontend download ingest report corpus train index labels tune sbert lite data eval dev-backend dev-frontend test test-backend test-frontend

setup: setup-backend setup-frontend

setup-backend:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

setup-frontend:
	cd frontend && npm install

# ---- data pipeline (run in this order) ----
download:          ## ~4.9 GB from Hugging Face
	cd backend && $(PY) -m pipeline.download
ingest:            ## JSONL -> Parquet per category
	cd backend && $(PY) -m pipeline.ingest
report:            ## docs/data_report.md
	cd backend && $(PY) -m pipeline.report
corpus:            ## tokenize + phrases
	cd backend && $(PY) -m pipeline.build_corpus
train:             ## tuned Word2Vec: skip-gram, 200 dims, window 8 (chosen on the dev split)
	cd backend && $(PY) -m pipeline.train_w2v --name sg_w8 --sg 1 --window 8
index:             ## product vectors (title x8 + reviews x0.25) + BM25 + review store
	cd backend && $(PY) -m pipeline.build_index
labels:            ## pool + label the 150 evaluation queries (rules + human overrides)
	cd backend && $(PY) -m pipeline.label_queries
tune:              ## dev-split tuning experiments (never touches the test split)
	cd backend && $(PY) -m pipeline.tune
sbert:             ## optional: Sentence-BERT vectors (needs requirements-sbert.txt)
	cd backend && $(PY) -m pipeline.build_sbert
lite:              ## small deploy index + deploy/reviewlens-artifacts.tar.gz (see docs/DEPLOY.md)
	cd backend && $(PY) -m pipeline.build_lite
data: ingest report corpus train index

eval:
	cd backend && $(PY) -m pipeline.evaluate --split dev

# ---- run ----
dev-backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
dev-frontend:
	cd frontend && npm run dev

# ---- tests ----
test: test-backend test-frontend
test-backend:
	cd backend && .venv/bin/pytest -q
test-frontend:
	cd frontend && npm test
