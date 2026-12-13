# Adoption Document Reconciliation Backend

(to whom it may concern: this is a rough claude readme we generated because these are instructions for local compilation, not the final publication. we will change it later -- this is tentative.)

(p.s.2: From now on, in an attempt to increase transparancy of our usage of the tool files that are marked with the suffix (AI) before the file extension means that it was majorily written by AI. We have committed towards keeping the content of said AI files human-made, or in other words, we told the AI what to do, and we used AI purely as a tool to help articulate and parse quite reduntant code that would have othewise been overly time consuming.)

A FastAPI backend for comparing historical Korean and English adoption records. It extracts
structured information, normalizes cross-language variations, links findings to source evidence,
and highlights differences that require human review.

The prototype does not determine which document is truthful, prove fraud, identify relatives, or
establish legal responsibility. Only fictional records should be used for public development and
demonstration.

## Tech stack

- Python 3.11+
- FastAPI and Uvicorn
- Pydantic v2
- Pillow and NumPy
- RapidFuzz and Double Metaphone
- NetworkX
- Optional PaddleOCR, PyTorch, and Transformers
- Pytest and HTTPX

## Installation

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
cp .env.example .env
```

On Windows PowerShell, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

The default installation supports synthetic demos, deterministic fallback extraction, and
reconciliation from precomputed OCR blocks.

## Run the backend

```bash
python3 -m uvicorn backend.app.main:app --reload
```

Open:

- API documentation: `http://127.0.0.1:8000/docs`
- Health endpoint: `http://127.0.0.1:8000/api/health`
- Demo cases: `http://127.0.0.1:8000/api/demo`

## Run tests

```bash
python3 -m pytest -q
```

## Optional OCR and local models

Live image uploads require the optional OCR and model dependencies. Use Python 3.10–3.12 for the
pinned PaddleOCR stack:

```bash
python3 -m pip install -r backend/requirements-ml.txt
```

Optional model weights can be placed under:

```text
models/
├── xlmr_adoption_ner/
└── xlmr_discrepancy_clf/
```

Without these dependencies or weights, the backend continues to use its deterministic fallback
pipeline. The health endpoint reports which processing modes are active.

## Main endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Reports backend and processing-engine status. |
| `GET` | `/api/demo` | Lists fictional demonstration cases. |
| `GET` | `/api/demo/{case_id}` | Runs a fictional precomputed case. |
| `POST` | `/api/reconcile/blocks` | Compares documents using supplied OCR blocks. |
| `POST` | `/api/reconcile` | Processes and compares uploaded image scans. |

Uploaded scans must be PNG, JPEG, TIFF, or WEBP. Default limits and allowed frontend origins can
be changed in `.env`.
