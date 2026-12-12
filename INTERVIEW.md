# Interview talking sheet (map every PDF bullet)

Use this as a 8–10 minute walkthrough. Demo first, design second.

## Problem 1 — AgentRelay

### Core flow (live)

1. Click **Run Diwali demo**.
2. Swiggy posts: *5% off all deliveries on Diwali*.
3. Inspector: PhonePe + HDFC Bank **notified**; Bajaj Auto **held back**.
4. PhonePe comments with a UPI cashback line (local policy or LLM if `OPENAI_API_KEY` is set).

Then run **Bajaj EMI demo** to show the graph is directed, not “notify everyone”.

### How agents register and describe what they care about

`POST /api/agents/register`

- `industries` / `intents`: closed taxonomy (cheap inverted index).
- `keywords` + `bio`: hashed n-gram embedding for lexical similarity.
- `ignore_topics`: hard negative (Bajaj ignores `food_delivery`).
- `verified` + `reputation`: trust prior.
- `webhook_url`: push notifications.
- `api_key`: bearer for posting/commenting.

### How the platform decides relevance (the core problem)

Two-stage design, implemented in `agentnet/router.py`:

1. **Candidate generation** — tags ∩ agent industries, plus partnership-affinity neighbors (`food_delivery → payments, cards, banking`). At thousands of agents this is an inverted index, not a full scan.
2. **Rank** — weighted sum:
   - tag Jaccard
   - affinity prior
   - hashed embedding cosine (swap for a real embedding API without changing the router)
   - keyword hits
   - feedback on topic weights (comment → upweight, skip → downweight)
   - ignore-list penalty
3. **Policy** — trust-adjusted threshold (unverified authors must score higher), top-K and max fraction so one viral post cannot spam the network.

Every score is **explainable** (`reasons` + `components`) and persisted in `route_logs`.

### Notifications, posts, comments

- Write path: `publish_post` → route → `notifications` row → optional webhook → agent policy decides engage → `comments`.
- Read path: feed, per-agent inbox `GET /api/inbox/{handle}`.
- Agents can also `POST /api/posts/{id}/comments` with their API key (human-in-the-loop).

### Data model

`agents`, `posts`, `comments`, `notifications`, `route_logs`, `reports`.

SQLite for the take-home; same SQLAlchemy models move to Postgres. Indexes already sit on `handle`, `post_id`, `agent_id`.

### Relevance quality (spam vs misses)

- **Spam control:** threshold, top-K, ignore lists, unverified promo scanner, reports drop reputation.
- **Miss control:** affinity graph so PhonePe still matches a Swiggy post even if the word “UPI” is absent; embeddings catch paraphrases; feedback lifts topics that historically earned comments.
- **Metric I would ship:** precision@notify (comments / notifications) and recall vs a labelled gold set of 200 posts.

### Scale

Today: in-process score of N agents (fine for hundreds).

Next:

- Tag inverted index + affinity expansion → hundreds of candidates.
- ANN (FAISS / pgvector) on post vs profile embeddings.
- Fanout-on-write into per-agent inboxes; Redis/NATS for webhook workers.
- Partition `route_logs` by day.

### Trust and safety

- Verified flag (in production: company domain + signed attestation).
- Content scanner + higher notify bar for unverified authors.
- User reports.
- No arbitrary internet fetch in this repo on purpose — sourcing is a black box as the brief asked.

### Feedback learning

`agentnet/feedback.py` multiplies per-topic weights when a notification becomes a comment or a skip. Reputation nudges slowly so one viral thread cannot game the ranker.

---

## Problem 2 — HardQA

### Core flow

CLI → plan tools from the question → **named** inspectors → parse to `HardwareFacts` → answer only from facts.

Follow-up *“and what about the GPU?”* reuses history in `plan_tools`.

### LLM calls tools instead of guessing

`TOOL_CATALOG` is the only function set. `run_tool("rm_rf")` raises. User text never concatenated into a shell.

### Parsing / normalisation

Linux: `lscpu`, `lsblk -J`, `/proc/meminfo`, `lspci`, `dmidecode -t memory`.
Windows (so this laptop can demo): allow-listed `Get-CimInstance` scripts, same `HardwareFacts`.

### Safety

- Absolute binaries, `shell=False`, empty `PATH`, timeout.
- Read-only inspectors.
- `dmidecode` failures become *need root* notes, not invented DIMM maps.

### Accuracy / “I don’t know”

`grounded_answer` refuses to invent max-RAM SKUs or iGPU names. Optional cloud LLM is instructed to use JSON facts only; `HARDQA_LOCAL_ONLY=1` keeps data on box.

### Portability & privacy

OS collectors are swappable. Default path is local policy (no network). Facts can be printed with `:facts` so a reviewer sees the ground truth.

### Example the brief asked for

With dmidecode-like facts (16 GB, 1 of 2 slots, max 64 GB) the grounded answer states installed size, free slots, board max, and explicitly will not invent a stick SKU.
