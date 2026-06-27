# HackerRank Orchestrate — Code

End-to-end multi-modal damage claim processor for the HackerRank Orchestrate hackathon.

## Structure

```
code/
├── main.py                  # CLI entry point — processes claims.csv → output.csv
├── evaluation/
│   └── main.py              # Evaluation entry point — scores against sample_claims.csv
└── pipeline/
    ├── data_loader.py        # CSV loading: claims, user history, evidence rules
    ├── image_encoder.py      # Encodes image paths for Gemini API
    ├── prompt_builder.py     # System prompt + per-claim user message builder
    ├── provider.py           # LLM backend abstraction (Gemini, Ollama)
    ├── risk_flags.py         # History-based risk flag extraction
    └── tests/               # pytest test suite
```

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set environment variables

```bash
cp .env.example .env
# Edit .env and add your GOOGLE_API_KEY
```

### 3. Run the processor

```bash
python code/main.py
# or specify custom paths:
python code/main.py --input dataset/claims.csv --output output.csv
```

## Environment Variables

| Env var | Required | Default | Description |
|---|---|---|---|
| `GOOGLE_API_KEY` | Yes (Gemini only) | — | Google Generative AI API key |
| `LLM_BACKEND` | No | `gemini` | Which backend to use: `gemini` or `ollama` |
| `OLLAMA_BASE_URL` | No | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | No | `llama3` | Model name to use with Ollama |

## Local LLM (Ollama) Backend

The pipeline supports a local LLM backend via [Ollama](https://ollama.com) as an alternative to Gemini.

> **Note:** The Ollama backend is text-only — image paths are ignored. `GOOGLE_API_KEY` is not required when `LLM_BACKEND=ollama`.

### Quick start

```bash
# Install and start Ollama (macOS/Linux)
brew install ollama            # or https://ollama.com/download
ollama run llama3              # pulls the model and starts the server

# Run the pipeline with local LLM
LLM_BACKEND=ollama python code/main.py
```

## Auto-Resume

If `output.csv` already contains N rows, the processor automatically skips the first N claims and continues from row N+1. No flags needed.

## Running Tests

```bash
pytest code/ -x -q
```
