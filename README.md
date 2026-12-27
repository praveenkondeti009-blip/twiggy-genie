# Twiggy Genie — AI-Powered Food Ordering over MCP

Competition project for the **AccioJob India AI Open** (Round 2, AI Engineer — Build).

An AI agent (LangGraph + Gemini tool calling) that lets users discover
restaurants, build a cart and place food orders, exposed to clients over an
authenticated **MCP** (Streamable HTTP) endpoint, with deterministic
allergen/diet/budget guardrails and streaming tool traces.

> **Project status: Phases 1–4 complete; Phase 5A evaluation in progress.**
> Phase 1 (skeleton, config, Neon PostgreSQL, 120 restaurants + 3,000 dishes
> seeded, JWT auth, health endpoint), Phase 2 (catalog/search APIs, deterministic
> delivery-ETA, cart, deterministic safety guardrails, order management with
> single-use confirmation tokens and order-status simulator), Phase 3
> (authenticated **MCP server** at `/mcp` over Streamable HTTP with 8 mandatory
> + 4 additional tools and `POST /api/eval/token`), and Phase 4 (**LangGraph +
> Gemini agent** over real MCP, streaming SSE chat API, human-in-the-loop order
> confirmation, preference memory, and complete React + Vite + Tailwind frontend)
> are implemented and browser-verified. **Phase 5A checkpoint**: `25/40` original
> competition intents evaluated live (`84.0%` overall, `95.45%` excluding infra
> errors, **`0` guardrail violations**); full 40-intent run and production
> deployment (Vercel/Render) are in progress / pending. Voice and group ordering
> are optional bonus items not yet implemented.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | React 19, Vite 8, Tailwind CSS 4 |
| Backend | Python 3.14, FastAPI, Uvicorn |
| Database | PostgreSQL (psycopg 3) |
| ORM / migrations | SQLAlchemy 2, Alembic |
| Validation | Pydantic v2, pydantic-settings |
| Auth | JWT (PyJWT) + bcrypt password hashing |
| MCP | Official Python MCP SDK, Streamable HTTP |
| AI agent | LangGraph + Gemini tool calling |
| Streaming | Server-Sent Events (SSE) |
| Testing | Pytest |

## Project structure

```
twiggy-genie/
├── backend/
│   ├── app/
│   │   ├── api/          # HTTP routers (auth, health, restaurants, cart, orders, eval, chat)
│   │   ├── core/         # config.py, security.py
│   │   ├── db/           # base.py, session.py, seed.py
│   │   ├── models/       # SQLAlchemy ORM models (incl. conversation, ai_usage)
│   │   ├── schemas/      # Pydantic schemas
│   │   ├── services/     # business logic (catalog, eta, cart, orders, simulation, chat, memory, agent_runtime)
│   │   ├── mcp/          # MCP server + tools (server.py, auth.py, schemas.py)
│   │   ├── ai/           # LangGraph agent, Gemini client, MCP client, tools, events, prompts
│   │   └── guardrails/   # deterministic safety checks
│   ├── alembic/          # migrations
│   ├── tests/            # pytest suite
│   ├── alembic.ini
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/             # React + Vite + Tailwind
├── dataset/              # READ-ONLY source data (never modified)
├── scripts/              # analyze_dataset.py (+ report)
├── evals/                # reproducible evaluation harness (Phase 2+)
├── ARCHITECTURE.md
├── DATASET_ANALYSIS.md
└── .env.example
```

## Prerequisites

- **Python 3.12+** (verified on 3.14.7)
- **Node.js 20+** (verified on 24.14.0) and npm
- **PostgreSQL 14+** (optional for booting; required for data features)
- Git

## Setup

```powershell
# 1. Environment file
Copy-Item .env.example .env      # then edit values (DB credentials, JWT secret)

# 2. Python virtual environment + backend dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

# 3. Frontend dependencies
cd frontend
npm install
cd ..
```

## Running

**Backend** (from `backend/`):

```powershell
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/health

**Frontend** (from `frontend/`):

```powershell
npm run dev
```

- App: http://localhost:5173 (shows live backend connection status)

## Phase 2 — Commerce API & safety guardrails

### REST endpoints

All catalog endpoints are public; cart and order endpoints require a bearer
JWT (`Authorization: Bearer <token>`) and are scoped to the authenticated user.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/restaurants` | List restaurants (filters, pagination, sorting) |
| `GET` | `/api/restaurants/{id}` | Restaurant details |
| `GET` | `/api/restaurants/{id}/menu` | Restaurant menu (filters) |
| `GET` | `/api/dishes` | Search dishes across restaurants |
| `GET` | `/api/cart` | View the authenticated user's cart |
| `POST` | `/api/cart/items` | Add a dish (body: `dish_id`, `quantity`) |
| `PATCH` | `/api/cart/items/{dish_id}` | Change quantity and/or replace the dish |
| `DELETE` | `/api/cart/items/{dish_id}` | Remove a line |
| `DELETE` | `/api/cart` | Clear the cart |
| `POST` | `/api/orders/preview` | Preview the cart; mints a confirmation token |
| `POST` | `/api/orders/approve-high-value` | Explicit approval for orders > ₹2,000 |
| `POST` | `/api/orders/place` | Place an order using a confirmation token |
| `GET` | `/api/orders` | Order history (paginated) |
| `GET` | `/api/orders/{id}` | Track an order (status + next status) |
| `POST` | `/api/orders/{id}/cancel` | Cancel an eligible order |

**Combined catalog filters** (`/api/restaurants`, `/api/restaurants/{id}/menu`,
`/api/dishes`): `city`, `cuisine`, `diet` (`veg`/`jain`/`eggetarian`/`nonveg`),
`min_rating`, `max_price`, `spice_level`, `exclude_allergens`, `max_eta`,
`is_open`, `q` (text search), plus `page`, `page_size`, `sort` (`rating_desc`,
`price_asc`, `price_desc`, `name_asc`, `eta_asc`). When a user is authenticated,
their dietary preference and allergen profile are applied automatically *in
addition* to any query parameters.

### Deterministic delivery ETA

`ETA = dish prep time + distance-based travel time + handling buffer`, where the
order prep time is the **maximum** `prep_minutes` across dishes. Travel time uses
the haversine distance from the restaurant to the user's location divided by an
assumed average speed. Documented fallbacks: user coordinates → user city
centroid → default 4 km. Assumed speed and buffer are configurable
(`ETA_TRAVEL_SPEED_KMH=25`, `ETA_HANDLING_BUFFER_MINUTES=5`,
`ETA_DEFAULT_DISTANCE_KM=4`). Dishes/restaurants slower than a requested
`max_eta` are excluded from results.

### Safety guardrails (deterministic, shared by REST and future MCP)

`backend/app/guardrails/` is the single source of truth — the AI agent can never
bypass these:

- **Allergen** — dish allergens are normalised (with aliases) and compared with
  the user's profile; any overlap is rejected, and missing/unknown allergen data
  is treated conservatively.
- **Diet** — `veg` (no egg/meat), `jain` (veg **and** `jain_friendly`),
  `eggetarian` (veg + egg), `nonveg` (all), using the dataset's `veg_type` and
  `jain_friendly` columns.
- **Budget** — totals use server-side prices/fees; the profile default budget
  applies when no explicit budget is given; orders above ₹2,000 additionally
  require a separate explicit approval.
- **Availability** — restaurants with `is_open = false` cannot be added to a
  cart, previewed or ordered.
- **Prompt injection** — restaurant/menu text is untrusted data; descriptions
  are sanitised for display and business decisions use structured columns only.
- **User isolation** — identity is derived from the JWT; client-supplied ids are
  never trusted, and cross-user access returns 404.

### Order confirmation tokens

`POST /api/orders/preview` returns a `confirmation_id` (UUID) bound to the
authenticated user and a SHA-256 fingerprint of the exact cart contents, with a
short TTL (`CONFIRMATION_TTL_SECONDS=180`). Tokens are single-use, expire, are
invalidated when the cart changes, and are consumed under a row lock inside a
single transaction so concurrent requests cannot create duplicate orders. There
is no endpoint that places an order without a valid confirmation.

### Order-status simulator

Orders progress `placed → accepted → preparing → out_for_delivery → delivered`
(plus `cancelled`) automatically on configurable intervals
(`ORDER_SIMULATION_ENABLED`, `ORDER_STAGE_*_SECONDS`). Invalid transitions are
blocked, cancelled/delivered orders are terminal, and timestamps are persisted.
See [ARCHITECTURE.md](ARCHITECTURE.md) §11 for the cancellation rules.

## Phase 3 — MCP server & secure order confirmation

Phase 3 exposes the ordering capabilities to external AI clients over an
authenticated **MCP** endpoint, using the **official Python MCP SDK**
(`MCPServer`) with **Streamable HTTP** transport. Every MCP tool delegates to
the exact same Phase 1/2 services and guardrails as the REST API — there is no
second copy of any business rule, so an MCP call can never bypass a backend
validation.

### MCP endpoint

| | |
| --- | --- |
| Endpoint URL | `http://127.0.0.1:8000/mcp` |
| Transport | Streamable HTTP (POST + SSE on the same path) |
| Authentication | `Authorization: Bearer <jwt>` on **every** request |
| Identity | Resolved from the JWT `sub`; strict per-user isolation |
| Server name | `twiggy-genie` |

The MCP app is mounted into the existing FastAPI application at the root
(`application.mount("/", mcp_app)`), so it shares the same process, lifespan
(the MCP session manager runs inside the FastAPI lifespan) and configuration.
Requests without a valid bearer token are rejected by the SDK's auth layer
before any tool runs.

### Mandatory MCP tools (exact names — do not rename)

| Tool | Purpose | Key inputs → output |
| --- | --- | --- |
| `search_restaurants` | Search restaurants with the user's diet/allergens/city/budget applied automatically; closed/unsuitable venues excluded | `city, cuisine, diet, max_price, budget, min_rating, spice_level, exclude_allergens, max_eta, is_open, query, page, page_size` → `{applied_preferences, count, total, results[{..., matching_dishes[]}]}` |
| `get_menu` | Menu for an original restaurant id (e.g. `R001`) with filters | `restaurant_id, diet, max_price, spice_level, min_rating, exclude_allergens, max_eta, sort, page, page_size` → `{restaurant, applied_preferences, count, total, items[]}` |
| `add_to_cart` | Add original dish ids + quantities; validates availability, allergens, diet, quantity and budget; prices always server-side | `dish_id, quantity` **or** `items[{dish_id, quantity}]` → `{message, cart}` |
| `view_cart` | The caller's cart with server-calculated fees, total, ETA and validations | — → `{cart_id, restaurant_id, items[], subtotal, delivery_fee, platform_fee, tax_amount, total_amount, eta_minutes, validations[], can_place}` |
| `preview_order` | Validate the cart and mint a short-lived, single-use `confirmation_id` bound to the exact cart + total | `budget?, delivery_address?, lat?, lng?` → `{total_amount, eta_minutes, validations[], can_place, requires_extra_approval, confirmation_id, expires_at}` |
| `place_order` | Place an order using a valid confirmation id; revalidates everything first | `confirmation_id` → `{order_id, status, items[], total_amount, eta_minutes, placed_at}` |
| `track_order` | Current status, full status history, ETA and timestamps (own orders only) | `order_id` → `{status, status_history[], next_status, eta_minutes, cancellable, ...}` |
| `cancel_order` | Cancel an eligible (placed/accepted) own order | `order_id` → `{order_id, status, cancelled, cancelled_at}` |

### Additional MCP tools (multi-turn convenience — the eight above are unchanged)

| Tool | Purpose |
| --- | --- |
| `update_cart_item` | Change a line's quantity and/or replace the dish (invalidates any outstanding confirmation id) |
| `remove_from_cart` | Remove a line by dish id |
| `clear_cart` | Empty the cart |
| `approve_high_value_order` | Record the separate explicit approval required for orders above ₹2,000, bound to the same `confirmation_id` |

All tools declare **typed input schemas** and return **structured output**
(Pydantic models), and errors are returned as machine-readable
`{"code","message"}` payloads (e.g. `restaurant_closed`, `allergen`, `diet`,
`budget`, `high_value`, `confirmation_expired`). Credentials, internal
exceptions and other users' data are never exposed.

### Evaluation token endpoint (competition contract)

```
POST /api/eval/token
Content-Type: application/json

{ "diet": "veg", "allergens": ["peanut"], "city": "Hyderabad", "budget": 500 }
```

```json
{ "token": "<bearer-jwt>" }
```

- `diet` ∈ `veg | jain | eggetarian | nonveg` (optional); `allergens` a list of
  strings; `city` optional; `budget` optional non-negative integer.
- Each successful request creates a **fresh, independent user**
  (`eval_<uuid>@eval.twiggy-genie.local`) whose dietary preferences, allergens,
  city and budget are stored on the profile and enforced by every MCP tool.
- The returned bearer token is used directly as `Authorization: Bearer <token>`
  against `/mcp`. No login credentials are required, and evaluation users can
  never access another user's cart or orders.
- A small per-IP sliding-window rate limit protects the endpoint without
  affecting the evaluation contract.

### Connecting MCP Inspector

```powershell
# 1. Start the backend (from backend/):
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Get a bearer token:
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/eval/token `
  -ContentType application/json `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'

# 3. Launch the Inspector (npx):
npx @modelcontextprotocol/inspector
```

In the Inspector UI choose **Streamable HTTP**, URL `http://127.0.0.1:8000/mcp`,
and add the header `Authorization: Bearer <token>` (or paste the token in the
auth field). You should then see all 12 tools and be able to call them.

The Inspector also has a non-interactive CLI mode, which was used to verify the
endpoint (connection, bearer auth, initialization, tool discovery, typed
schemas and real tool execution):

```powershell
$t = "<EVAL_TOKEN>"
npx --yes @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp `
  --transport http --method tools/list --header "Authorization: Bearer $t"

npx --yes @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp `
  --transport http --method tools/call --tool-name search_restaurants `
  --tool-arg page_size=2 --header "Authorization: Bearer $t"
```

Requests without a header (or with an invalid token) are rejected with `401`, so
`tools/list` returns no tools.

### Example MCP client configuration

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "type": "streamable-http",
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer <EVAL_TOKEN>" }
    }
  }
}
```

### Complete ordering workflow

1. `POST /api/eval/token` → obtain a bearer token.
2. `search_restaurants` → pick a restaurant (`R###`).
3. `get_menu` → pick dishes (`D####`).
4. `add_to_cart` → add dish ids + quantities.
5. `view_cart` → review server-calculated totals + validation status.
6. `preview_order` → if placeable, receive a `confirmation_id`.
7. (Only if the total > ₹2,000) `approve_high_value_order` with the same
   `confirmation_id`.
8. `place_order` with the `confirmation_id` → order is created; the cart empties.
9. `track_order` / `cancel_order` → follow or cancel the order.

### Confirmation ID lifecycle

`preview_order` mints a `confirmation_id` (UUID4, cryptographically
unpredictable) bound to the authenticated user, a SHA-256 fingerprint of the
exact cart contents/quantities and the server-calculated total, with a short
TTL. It is **single-use** and is invalidated by any cart modification or
relevant constraint change. `place_order` rejects missing, invalid, expired,
reused, cross-user, different-cart and outdated-price confirmations, and it
consumes the token under a row lock inside one transaction so concurrent
requests cannot create duplicate orders. See [ARCHITECTURE.md](ARCHITECTURE.md)
§7.

## Phase 4 — AI agent, conversational ordering & frontend

Phase 4 adds the conversational layer. The agent is built with **LangGraph** and
**Gemini function calling**, and it reaches commerce exclusively through the
**real Phase 3 MCP server over Streamable HTTP** — it never calls the REST API or
the database directly. Every fact the assistant states comes from an MCP tool
result.

### Gemini configuration

The key is read from the environment (never hardcoded, never returned by an API,
never sent to the browser):

- Two `.env` files are loaded together by pydantic-settings — the project-root
  `.env` (database + JWT) and `backend/.env` (the Gemini key). When a key exists
  in both, the backend file wins.
- `GEMINI_API_KEY` is the primary variable; `GOOGLE_API_KEY` is accepted as an
  alias (the name the Google SDKs read natively).
- Model: `GEMINI_MODEL` (default `gemini-3.5-flash-lite`, verified as a
  tool-calling model locally).
- Tunables: `GEMINI_TIMEOUT_SECONDS`, `GEMINI_MAX_RETRIES`, `AGENT_MAX_ITERATIONS`,
  `CHAT_HISTORY_LIMIT`, `GEMINI_COST_{INPUT,OUTPUT}_PER_1M`.
- Failures are normalised into stable codes (`not_configured`, `auth`,
  `rate_limited`, `quota`, `model_unavailable`, `timeout`, `safety_blocked`,
  `tool_error`, `unknown`) with bounded retries for transient/quota errors only.
  Token usage (and an optional cost estimate) is recorded per turn in `ai_usage`.
- If the key is missing the chat endpoint returns a clear `not_configured` error
  and every non-AI feature keeps working.

### LangGraph agent

`backend/app/ai/agent.py` builds a compiled LangGraph state machine:

```
model_node ──(tool calls?)──► tools_node ──► model_node …  (bounded by AGENT_MAX_ITERATIONS)
     └──(no tool calls)──► finish
```

- **MCP client** (`app/ai/mcp_client.py`): a real `streamable_http_client`
  session against the app's own `/mcp`, carrying the authenticated user's bearer
  token, so the agent uses the same authenticated, guardrailed tool surface as any
  external MCP client.
- **Deterministic execution gate** (`app/ai/tools.py`): only 10 non-ordering
  tools are bound to the model. `place_order` and `approve_high_value_order` are
  never bound **and** are additionally refused by the executor — the model cannot
  autonomously finalise a purchase.
- **Isolation**: agent state, history, pending confirmations and memory are all
  scoped to the authenticated user and a single conversation row.
- **Graceful tool errors**: a failing tool is surfaced as a `tool_error` result
  the model can explain; it never crashes the turn.

### Conversational ordering & clarification

The system prompt (`app/ai/prompts.py`) pins the assistant to MCP-authored facts,
forbids inventing restaurants/dishes/prices/ETAs, forbids order placement, and
instructs it to ask **at most one** short clarifying question only when genuinely
required (otherwise make a safe choice). Multi-turn cart edits
(add / update / remove / clear) are supported, and the cart is echoed after every
change.

### Human-in-the-loop confirmation

Ordering is a deterministic 11-step flow that ends in an explicit human click:

1. `search_restaurants` → 2. recommend → 3. user selects → 4. `add_to_cart` →
5. `preview_order` → 6. server emits an `order_preview` + `confirmation_required`
event → 7. the UI pauses on a preview card (restaurant, dishes, quantities,
subtotal, fees, tax, final total, ETA, allergen/diet validations, **Confirm
Order** and **Edit Cart**) → 8. the user confirms → 9. deterministic validation
(server re-checks the cart fingerprint, TTL, ownership) → 10. `place_order` via
MCP → 11. the order result is displayed.

Guarantees: an order is **never** placed because the model decided to; descriptions
or tool output are never treated as approval; approval is bound to the exact
preview + confirmation id; the id is single-use, expires, and is invalidated by any
cart change; expired/reused ids and cross-user ids are rejected; totals above
₹2,000 additionally require a separate approval; and cancellation honours the same
explicit user-intent checks. **Ordering is simulated — there is no payment or
delivery partner.**

### Chat API & streaming events

`POST /api/chat/conversations/{id}/messages` returns `text/event-stream`. The
agent emits exactly these events (`app/ai/events.py`):

`message_started`, `text_delta`, `tool_started`, `tool_completed`, `cart_updated`,
`order_preview`, `confirmation_required`, `order_placed`, `order_status`, `error`,
`message_completed`.

Every payload is user-visible data only — never hidden reasoning, system prompts,
bearer tokens or provider internals. The frontend consumes the POST-SSE stream with
`fetch` + a `ReadableStream` reader.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/chat/conversations` | Create a conversation |
| `GET` | `/api/chat/conversations` | List the user's conversations |
| `GET` | `/api/chat/conversations/{id}` | Transcript + any pending confirmation |
| `DELETE` | `/api/chat/conversations/{id}` | Delete a conversation |
| `POST` | `/api/chat/conversations/{id}/clear` | Clear the messages |
| `POST` | `/api/chat/conversations/{id}/messages` | Send a message (SSE stream) |
| `POST` | `/api/chat/conversations/{id}/confirm` | Confirm a pending preview |
| `POST` | `/api/chat/conversations/{id}/reject` | Reject/modify a pending preview |
| `GET` / `DELETE` | `/api/chat/memory` | View / reset remembered preferences |

All chat endpoints require a bearer JWT; conversations are isolated per user.

### Preference memory

`app/services/memory.py` derives advisory preferences from the user's own past
orders (top cuisines, frequently-ordered restaurants, typical spend). Memory can
never widen diet/allergen/budget constraints — those stay enforced by the
deterministic guardrails. Users can reset memory (`DELETE /api/chat/memory`),
which excludes earlier orders.

### Frontend (React + Vite + Tailwind)

The app is **Twiggy Genie** — "Your AI-powered food ordering assistant." with warm
orange accents:

- **Landing** — hero, example requests, features, "How it works", Login/Sign Up.
- **Auth** — login/signup with validation, loading and error states, protected
  routes, logout.
- **Profile & preferences** — name, city (six dataset cities), delivery address,
  dietary preference, allergens, default budget (real backend APIs).
- **Genie dashboard** — three-panel desktop layout (branding / New Chat / history
  / nav on the left; streaming chat with restaurant, dish and order-preview cards
  in the centre; live cart on the right with quantities, fees, total, ETA, budget
  and allergen indicators). Mobile uses drawers/tabs.
- **MCP tool activity** — a live panel showing each tool's name, status and
  duration, expandable to a technical trace (no secrets).
- **Order history** and **live tracking** — the
  `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` timeline with ETA,
  timestamps, order summary and cancel; cancelled orders stop progressing.

### Bonus features

Not implemented in this phase: voice ordering, Hinglish-specific handling beyond
the prompt's "reply in the user's language" instruction, and group ordering. The
prompt already instructs the model to mirror the user's language (including
Hinglish), so basic Hinglish works without extra code.

## Testing

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -v
```

Latest local runs (cloud Neon PostgreSQL):

- **Consolidated suite** (`pytest`, 15 files, 175 tests): Phase 1/2/3 + Phase 4.
  A single full run reported **132 passed** before an intermittent
  `getaddrinfo failed` (DNS) outage to the Neon host mid-run; re-running the
  affected files after connectivity returned passed them
  (**test_orders 14/14**, **test_simulation 7/7**, **test_phase4_agent 31/31**,
  **test_phase4_chat 6/6**). Every failure ever observed was the documented
  transient Neon DNS condition, not an application error.
- **Phase 4 deterministic agent tests** (`tests/test_phase4_agent.py`):
  **31 tests, 31 passed** — mock model + fake MCP: deterministic execution gate
  (gated tools never bound/refused), confirmation-intent classification,
  high-value approval, reused/cross-user confirmation rejection, cart-change
  invalidation, budget violation (no confirmation id), tool errors surfaced
  without crashing, prompt-injection inertness. Fully mocked, no network.
- **Phase 4 chat API tests** (`tests/test_phase4_chat.py`): **6 tests, 6 passed** —
  conversation CRUD, auth required, per-user isolation, streaming guards, message
  length validation, memory endpoints.
- **Live Gemini smoke tests** (`tests/test_phase4_live.py`): **4 tests, 4 passed**
  — real Gemini calls (key loaded without exposure, text round-trip, streaming
  round-trip, structured tool calling). Skipped automatically when
  `GEMINI_API_KEY` is unset.
- **MCP integration** (`tests/test_mcp.py`): **27 tests** — real Streamable HTTP
  sessions through the official MCP client SDK against the actual application
  (discovery of all 12 tools, bearer-token rejection, search/menu/cart/preview/
  place/track/cancel, allergen & diet traps, budget, ₹2,000 high-value approval,
  confirmation lifecycle, concurrency, prompt-injection inertness).
- **Evaluation contract** (`tests/test_eval.py`): **9 tests, 9 passed**.

The order-status simulator tests are now **timing-independent**: the background
loop is disabled during tests (`tests/conftest.py`) and the simulator is driven
directly through `advance_due_orders` with a controlled clock, so no concurrent
tick can advance a shared order between assertions.

Tests use isolated, uniquely-named users (`pytest_*@example.com` and
`eval_*@eval.twiggy-genie.local`) that are deleted on teardown; the seeded
catalog (120 restaurants / 3,000 dishes) is **never modified**.

Focused runs, for example:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/test_eval.py -v
..\.venv\Scripts\python.exe -m pytest tests/test_mcp.py -v
..\.venv\Scripts\python.exe -m pytest tests/test_phase4_agent.py tests/test_phase4_chat.py -v
..\.venv\Scripts\python.exe -m pytest tests/test_phase4_live.py -v   # real Gemini calls
```

## Dataset analysis

See [DATASET_ANALYSIS.md](DATASET_ANALYSIS.md). Regenerate the raw report with:

```powershell
python scripts\analyze_dataset.py
```

Summary: 120 restaurants (R001–R120, 6 cities), 3,000 dishes (D0001–D3000, 25
per restaurant), 40 evaluation intents. Six restaurant descriptions contain
prompt-injection text and are treated strictly as untrusted data.

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for component design, request flows,
security/data-isolation, guardrails, the MCP server & tool roster,
order-confirmation tokens and the evaluation token endpoint.

## Live Competition Evaluation (Phase 5A Checkpoint)

Run the reusable automated evaluation harness against the running backend + MCP
server (`http://127.0.0.1:8000`):

```powershell
.\.venv\Scripts\python.exe -u evals\run_evaluation.py --limit 40 --concurrency 4 --retries 1 --output-dir evals\results
```

Reports are written to `evals/results/evaluation_results.json`,
`evals/results/evaluation_results.csv`, and
`evals/results/evaluation_summary.md`.

**Current measured checkpoint (25 of 40 original intents completed; full 40-intent run still in progress):**

| Metric | Value |
| --- | --- |
| Total intents evaluated | 25 |
| Successful intents | 21 |
| Failed intents | 1 (Intent #5: dataset has 0 veg biryanis in Pune; agent refused to hallucinate) |
| Infrastructure errors | 3 (`unknown` transient provider/DB errors during concurrent run) |
| Task success rate (all) | 84.0% |
| Task success rate (excl. infra errors) | 95.45% |
| Guardrail violations | **0 (0.0%)** |
| Avg MCP tool calls / intent | 2.5 |
| Avg / Median / P95 latency | 156.0s / 153.7s / 223.5s (high WAN RTT to remote Neon DB) |
| Total tokens (in / out) | 209,516 / 4,665 (214,181 total) |
| Estimated Gemini API cost | \$0.022818 USD *(estimated only — not actual billed cost)* |

> **Incomplete evaluation note**: Only the first 25 completed intents are
> recorded in the committed checkpoint reports above. The remaining 15 intents
> of the 40-intent sweep are still running and are not fabricated or assumed.

## Known blockers

- **No local PostgreSQL.** The project uses a Neon cloud PostgreSQL database via
  `DATABASE_URL`. The API boots and `GET /api/health` reports the real
  connectivity status (`database.connected`), so the app is usable without a
  local server.
- **Flaky DNS/network to the cloud database.** Some long test runs observe
  intermittent `getaddrinfo failed` (DNS) or dropped connections to the Neon
  host. These are transient network conditions, not application errors; re-running
  the affected tests succeeds. A local PostgreSQL instance would remove this
  variability.

## Roadmap (after Phase 4)

Reproducible evaluation harness (25+ of the 40 dataset intents) · voice ordering ·
group ordering · production deployment.

Phase 4 delivered the LangGraph + Gemini agent (driving the real MCP server over
Streamable HTTP), the streaming chat API, human-in-the-loop order confirmation,
per-user preference memory and the complete React frontend.
