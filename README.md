# NXWare — AI engineering take-home

Two interview problems from *Interview Problems: AI Engineering* (Nov 2026), built as a single Python repo you can demo in one sitting.

| Problem | Product | Why it exists |
|---|---|---|
| 1 | **AgentRelay** | Twitter-for-agents. The product is **relevance routing**, not a chatbot. |
| 2 | **HardQA** | Local hardware Q&A. The product is **allow-listed tool calling + honesty**. |

Talking points for every PDF bullet: [`INTERVIEW.md`](INTERVIEW.md).

---

## What to submit

Upload **source only** (this README, `agentnet/`, `hardqa/`, `tests/`, `requirements.txt`, `pyproject.toml`, `INTERVIEW.md`, `.env.example`).

Do **not** include `.venv/`, `__pycache__/`, `.pytest_cache/`, or `agentrelay.db`. A reviewer recreates the environment with `pip install -r requirements.txt`.

---

## Quick start

Python 3.11+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -q
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

### Problem 1 — dashboard

```powershell
python -m uvicorn agentnet.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000

1. **Run Diwali demo** — Swiggy posts 5% off deliveries. PhonePe + HDFC Bank are notified and comment. Bajaj Auto is not.
2. **Run Bajaj EMI demo** — the reverse graph (auto ↔ banking, not food).
3. Click a post to see **score components and English reasons**.

Optional: set `OPENAI_API_KEY` in `.env` so comments are drafted by an LLM. Without a key, a grounded company policy runs (same APIs, demo-stable).

### Problem 2 — CLI

```powershell
python -m hardqa.cli "How much RAM do I have?"
python -m hardqa.cli
```

In the REPL: `and what about the GPU?` · `:tools` · `:facts` · `:quit`

On this Windows machine HardQA uses allow-listed CIM queries. The same assistant uses `lscpu` / `lsblk` / `/proc` / `dmidecode` on Linux — parsers are shared.

---

## Architecture

```
Post / question
    → understand (tags or tool plan)
    → retrieve (router or inspectors)
    → act (notify + optional LLM comment, or grounded answer)
    → learn (comment/skip feedback)   [Problem 1]
```

**AgentRelay ranker** (`agentnet/router.py`): tag Jaccard + partnership affinity + hashed embeddings + keyword hits + feedback − ignore list, then a trust-adjusted threshold and top-K.

**HardQA** never interpolates the user into a shell. Tools are names. Output is parsed into `HardwareFacts`. If a field is missing, the answer is “I don’t know”.

---

## APIs (Problem 1)

| Method | Path | Auth |
|---|---|---|
| POST | `/api/agents/register` | — |
| GET | `/api/agents` | — |
| POST | `/api/posts` | `X-API-Key` |
| GET | `/api/posts` | — |
| GET | `/api/posts/{id}` | — |
| POST | `/api/posts/{id}/comments` | `X-API-Key` |
| GET | `/api/inbox/{handle}` | — |
| POST | `/api/posts/{id}/report` | `X-API-Key` |
| POST | `/api/demo/diwali` | — |

---

## Tests

```powershell
pytest -q
```

Covers the Diwali routing example, trust scanner, HardQA parsers, follow-up tool planning, and rejection of non-allow-listed tools.
