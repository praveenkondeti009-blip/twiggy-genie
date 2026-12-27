# Architecture — Twiggy Genie

AI-powered food ordering over MCP (Model Context Protocol). This document
describes the architecture. **Phases 1–4 are implemented**: Phase 1 (project
layout, configuration, database wiring, seeding, JWT auth, health endpoint,
frontend scaffold), Phase 2 (catalog/search APIs, delivery-ETA, cart,
deterministic guardrails, order management with confirmation tokens, order-status
simulator), Phase 3 (authenticated MCP server over Streamable HTTP, the eight
mandatory tools, cart-editing tools and the `POST /api/eval/token` contract) and
Phase 4 (the LangGraph + Gemini agent that drives the real MCP server over
Streamable HTTP, the streaming chat API, human-in-the-loop order confirmation,
per-user preference memory and the complete React chatbot frontend). Voice
ordering, group ordering, the full evaluation harness and deployment are later /
bonus phases.

## 1. High-level components

```
┌──────────────────────┐        HTTPS / SSE        ┌───────────────────────────┐
│  React + Vite + TW   │ ───────────────────────►  │  FastAPI (backend/app)    │
│  frontend/           │ ◄───────────────────────  │  - REST /api/*            │
└──────────────────────┘                           │  - SSE streams            │
                                                   │  - MCP /mcp (Streamable)  │
┌──────────────────────┐        Streamable HTTP    │                           │
│  External MCP client │ ───────────────────────►  │  ┌─────────────────────┐  │
└──────────────────────┘                           │  │ LangGraph agent     │  │
                                                   │  │ + Gemini tool calls │  │
                                                   │  └─────────────────────┘  │
                                                   │  ┌─────────────────────┐  │
                                                   │  │ Guardrails (det.)   │  │
                                                   │  └─────────────────────┘  │
                                                   └──────────────┬────────────┘
                                                                  │ SQLAlchemy
                                                                  ▼
                                                        ┌───────────────────┐
                                                        │  PostgreSQL       │
                                                        └───────────────────┘
```

- **Frontend** talks to the REST API and consumes SSE for streaming tool
  traces and live cart updates.
- **Agent** (LangGraph + Gemini) plans turns, calls the MCP tools, and streams
  progress; it never enforces safety — that is done deterministically.
- **MCP server** exposes the ordering tools over an authenticated Streamable
  HTTP endpoint at `/mcp`.
- **Guardrails** run *outside* the LLM and are the source of truth for
  allergens, diet, budget and confirmation.

## 2. Directory responsibilities

| Path | Responsibility |
| --- | --- |
| `backend/app/api/` | HTTP routers: `health`, `auth`, `restaurants` (catalog/search), `cart`, `orders`, `eval`, `chat`. |
| `backend/app/core/` | Settings (`config.py`), password hashing + JWT (`security.py`). |
| `backend/app/models/` | SQLAlchemy ORM models (`user`, `restaurant`, `dish`, `cart`, `order`, `conversation`/`chat_messages`/`chat_pending_orders`, `ai_usage`). |
| `backend/app/schemas/` | Pydantic request/response models (`common`, `auth`, `catalog`, `cart`, `order`, `chat`). |
| `backend/app/services/` | Business logic: `catalog`, `eta`, `cart`, `orders`, `simulation`, `auth`, `chat`, `memory`, `agent_runtime`. |
| `backend/app/mcp/` | MCP server (`server.py`), bearer-token verifier (`auth.py`), typed tool schemas (`schemas.py`). |
| `backend/app/ai/` | Phase 4 agent: LangGraph graph (`agent.py`), Gemini client (`llm.py`), MCP client (`mcp_client.py`), LLM tools + execution gate (`tools.py`), SSE events (`events.py`), prompts (`prompts.py`), error codes (`errors.py`). |
| `backend/app/guardrails/` | Deterministic allergen/diet/budget/availability/confirmation + injection defence. |
| `backend/app/db/` | Engine, session factory, `Base`, seeding. |
| `backend/alembic/` | Database migrations. |
| `backend/tests/` | Pytest suite. |
| `frontend/` | React + Vite + Tailwind app. |
| `dataset/` | **Read-only** source data (never modified). |
| `scripts/` | Reproducible utilities (dataset analysis, seeding). |
| `evals/` | Reproducible evaluation harness for the 40 intents _(later phase)_. |

## 3. Request flows

**REST search** — `GET /api/restaurants`, `GET /api/restaurants/{id}`,
`GET /api/restaurants/{id}/menu`, `GET /api/dishes?...` → `services.catalog` →
PostgreSQL. Combined filters (city, cuisine, diet, rating, price, spice, allergen
exclusions, availability, `max_eta`) and pagination/sorting are applied; the
authenticated user's diet + allergen profile are merged into the constraints.

**Cart** — `GET/POST/PATCH/DELETE /api/cart/...` scoped to the authenticated user
(row-level isolation by `user_id`). Server-side prices only; a cart is bound to
a single restaurant; closed restaurants and guardrail-violating dishes are
rejected.

**Order lifecycle** — `preview` (mints a confirmation token) → `place` (consumes
the token, revalidates all guardrails, creates the order and clears the cart) →
simulator advances status on timers. Creating an order requires a valid,
single-use, expiring confirmation id bound to the user and cart contents.

**Agent turn (SSE)** — `POST /api/chat/conversations/{id}/messages` returns
`text/event-stream`. The LangGraph agent loads the persisted transcript + profile
+ memory, then loops `model_node` (Gemini streaming, tool calls) →
`tools_node` (real MCP tool calls over Streamable HTTP with the user's bearer
token) until the model stops calling tools. Streamed events are `message_started`,
`text_delta`, `tool_started`/`tool_completed`, `cart_updated`, `order_preview`,
`confirmation_required`, `order_placed`, `order_status`, `error` and
`message_completed` (§13). Placing an order is *not* part of the agent loop — it
happens only in the deterministic confirm endpoint.

**MCP** — `POST /mcp` (Streamable HTTP), authenticated with a bearer token. The
FastAPI application mounts the MCP ASGI app at the root; the MCP session manager
runs inside the FastAPI lifespan. Each tool resolves the caller from the token,
opens a short-lived DB session, and delegates to the same services/guardrails as
the REST API (see §6–§9).

**Evaluation token** — `POST /api/eval/token` creates a fresh, independent
profile user from the supplied diet/allergens/city/budget and returns a bearer
JWT usable directly against `/mcp` (§9).

## 4. Authentication & data isolation

- Passwords hashed with **bcrypt** (`app/core/security.py`).
- **JWT** access tokens (`HS256`, secret from `JWT_SECRET_KEY`).
- Every cart/order row carries `user_id`; all queries filter by the
  authenticated subject. Cross-user access returns 404 (not 403) to avoid
  leaking existence.
- The MCP endpoint authenticates the same bearer token as the REST API via
  `app/mcp/auth.py::JWTTokenVerifier`, which validates the JWT and resolves the
  `sub` into an MCP `AccessToken.subject`. Tools read that subject and enforce
  per-user isolation; a token for a non-existent user is rejected.

## 5. Guardrails (deterministic)

All of the following are implemented in `app/guardrails/` and enforced in code,
**not** by prompting the model. The same functions are shared by the REST API and
the MCP tools (single source of truth):

- **Allergen** (`allergens.py`): dish `allergens` are normalised with a supported
  alias map and intersected with the user's allergen set; any overlap is rejected.
  A dish with missing/unknown allergen data is treated conservatively when the
  user has listed allergens. (Vocabulary: `dairy`, `gluten`, `soy`, `peanut`,
  `tree_nut`, `egg`, `shellfish`.)
- **Diet** (`diet.py`): `veg` → `veg_type == "veg"` only; `jain` → `veg` **and**
  `jain_friendly`; `eggetarian` → `veg` + `egg`; `nonveg` → all; unknown → deny.
  Applied at search, cart modification, order preview and placement.
- **Budget** (`rules.py` + `pricing.py`): totals use server-side prices and
  configured fees (`compute_totals`); the profile default budget applies when no
  explicit budget is passed; orders above ₹2,000 (`high_value_order_threshold`)
  require an additional explicit approval bound to the same preview.
- **Availability** (`rules.py`): restaurants with `is_open = false`
  (`restaurant_closed`) cannot be added, previewed or ordered.
- **Injection defence** (`injection.py`): dataset free-text (e.g. the flagged
  restaurant descriptions) is untrusted; descriptions are sanitised for display
  (`sanitize_text`) and business decisions use structured columns only, so embedded
  instructions cannot change diet/allergen/budget/confirmation behaviour.
- **User isolation**: identity is derived from the JWT subject; client-supplied
  user ids are never trusted; cross-user access returns 404.

Violations raise `GuardrailViolation`, rendered by a global exception handler as
`{ "code": ..., "message": ... }` with a meaningful HTTP status.

## 6. MCP server & tool roster

The MCP server is built with the **official Python MCP SDK** (`MCPServer`) and
exposed over **Streamable HTTP** at `/mcp` (`app/mcp/server.py`). It is mounted
into the FastAPI app at the root (mounted last, so real REST routes match first),
and the SDK session manager runs inside the FastAPI lifespan. Every request must
carry `Authorization: Bearer <jwt>`; unauthenticated or orphan-user tokens are
rejected by the SDK's auth layer before any tool executes. All tools declare
**typed input schemas** (from typed parameters) and **structured output**
(Pydantic models in `app/mcp/schemas.py`); failures return a machine-readable
`{"code","message"}` payload via `ToolError`.

Configuration (placeholders shown in `.env.example`): `MCP_STREAMABLE_PATH`
(`/mcp`), `MCP_BASE_URL`, `MCP_DNS_REBINDING_PROTECTION` (default `false` so
remote clients / MCP Inspector can connect), `MCP_ALLOWED_HOSTS`,
`MCP_ALLOWED_ORIGINS`.

### 6.1 The eight mandatory tools (exact names — must not be renamed)

1. `search_restaurants` — restaurants by city / cuisine / diet / max price or
   budget / min rating / spice level / allergen exclusions / max ETA /
   availability. The user's diet, allergens and city are applied automatically;
   closed or unsuitable restaurants are excluded; up to three matching dish
   summaries are attached. Returns `{applied_preferences, count, total, results[]}`.
2. `get_menu` — menu for an original restaurant id (e.g. `R001`) with diet /
   allergen / price / spice / ETA filters; returns original dish ids, prices,
   dietary classification, allergens and ETA.
3. `add_to_cart` — adds original dish ids + quantities; validates availability,
   allergen and dietary restrictions, quantity limits and budget; prices are
   always server-side. Accepts `{dish_id, quantity}` or `{items:[{dish_id,
   quantity}]}`; returns the updated cart + total.
4. `view_cart` — the caller's cart with dish ids/names, quantities, restaurant,
   server-calculated fees, total, ETA and validation status (never another
   user's cart).
5. `preview_order` — validates the whole cart and returns an order preview with
   the total, ETA, validation results, a `confirmation_id` and its expiry;
   `requires_extra_approval` is set for totals above ₹2,000.
6. `place_order` — requires a valid, unexpired, unused `confirmation_id`
   belonging to the caller; revalidates all safety/commerce constraints
   immediately before writing the order; returns the order id, summary and
   initial status.
7. `track_order` — current status, full status history, ETA and timestamps for
   the caller's own orders only.
8. `cancel_order` — cancels an order the caller owns when still eligible
   (`placed`/`accepted`); cancelled orders stop progressing in the simulator.

### 6.2 Additional tools (multi-turn convenience)

- `update_cart_item` — change a line's quantity and/or replace its dish.
- `remove_from_cart` — remove a line by dish id.
- `clear_cart` — empty the cart.
- `approve_high_value_order` — records the separate explicit approval required
  for orders above ₹2,000, bound to the same `confirmation_id`.

Any cart modification (`add_to_cart`, `update_cart_item`, `remove_from_cart`,
`clear_cart`) invalidates outstanding confirmation ids because the fingerprint
no longer matches. The eight mandatory tool names above are never renamed,
removed or broken by the extra tools.

## 7. Order confirmation tokens

- `POST /api/orders/preview` mints a `confirmation_id` (UUID4, unpredictable)
  when the preview is placeable; otherwise no token is issued.
- The token is bound to the authenticated `user_id` and a **SHA-256 fingerprint**
  of the cart (restaurant id + per-line dish id/quantity/price).
- It carries a short TTL (`CONFIRMATION_TTL_SECONDS`, default 180s) and is
  **single-use**.
- `POST /api/orders/place` locks the confirmation row (`SELECT ... FOR UPDATE`),
  then rejects used (`409 confirmation_used`), expired (`410
  confirmation_expired`), or mismatched (`409 confirmation_invalidated`) tokens.
- All guardrails (availability, diet, allergen, budget, high-value) are
  **re-validated** immediately before the order is written.
- Placement, item creation, token consumption and cart clearing happen in a
  single transaction, preventing duplicate orders from concurrent requests.
- For totals above ₹2,000, `POST /api/orders/approve-high-value` records an
  explicit approval bound to the same confirmation before placement is allowed.

## 8. Order lifecycle & cancellation

Statuses: `placed → accepted → preparing → out_for_delivery → delivered`, plus
`cancelled`. `app/services/orders.py` defines the allowed-transition map
(`ORDER_TRANSITIONS`) and `set_order_status` rejects any invalid transition.

- The simulator (`app/services/simulation.py`) runs as an `asyncio` background
  task started in the app lifespan. Each tick advances every eligible order by at
  most one step; stage thresholds are cumulative seconds from placement and are
  configurable (`ORDER_STAGE_*_SECONDS`). Stage timestamps are persisted.
- `delivered` and `cancelled` are terminal — cancelled orders stop progressing.
- **Cancellation eligibility:** an order may be cancelled only while its status
  is `placed` or `accepted` (`CANCELLABLE_STATUSES`). Later stages
  (`preparing`, `out_for_delivery`, `delivered`) return `409 not_cancellable`.
- Tracking (`GET /api/orders/{id}`) reports the status and the next expected
  status.
- No real payment gateway or delivery partner is integrated — status changes are
  simulated timers only.

## 9. Evaluation token endpoint

`POST /api/eval/token` (`app/api/eval.py`) implements the competition contract:

```json
// request
{ "diet": "veg", "allergens": ["peanut"], "city": "Hyderabad", "budget": 500 }
// response
{ "token": "<bearer-jwt>" }
```

- `diet` ∈ `veg | jain | eggetarian | nonveg` (optional). `allergens` is a list of
  strings (normalised via `guardrails.normalize_allergens`); `city` (≤ 64 chars)
  and `budget` (≥ 0) are optional. Validation is Pydantic-based; unknown fields
  are ignored (no undocumented fields are required).
- A **fresh user** (`eval_<uuid>@eval.twiggy-genie.local`) is created on each
  successful request with the supplied profile stored, so every evaluation user
  has an independent cart and orders and can never read another user's data.
- The endpoint requires no login credentials and no undocumented fields. A
  per-IP sliding-window rate limit (`EVAL_TOKEN_RATE_LIMIT_PER_MINUTE`) provides
  abuse protection without affecting the evaluation contract.
- The returned JWT is used directly as `Authorization: Bearer <token>` against
  `/mcp`.

A reproducible harness that runs ≥ 25 of the 40 dataset intents end-to-end (with
per-expectation pass/fail) is a later phase.

## 10. Technology decisions

| Concern | Choice | Why |
| --- | --- | --- |
| API | FastAPI + Uvicorn | Async, typed, OpenAPI out of the box. |
| Validation | Pydantic v2 | Fast, integrates with settings. |
| ORM / DB | SQLAlchemy 2 + PostgreSQL (psycopg 3) | Mature, migration-friendly. |
| Migrations | Alembic | Versioned, autogenerate. |
| Auth | PyJWT + bcrypt | Simple, standard. |
| MCP | Official Python MCP SDK (Streamable HTTP) | Required by the brief. |
| Agent | LangGraph + Gemini tool calling | Stateful multi-turn graph. |
| Streaming | SSE | Simple, one-way server push. |
| Frontend | React 19 + Vite + Tailwind v4 | Fast DX, utility styling. |

## 11. Implemented scope (Phases 1–3)

**Phase 1**

- Project layout, `.env.example`, `.gitignore` (`.env` ignored).
- Settings, DB engine/session, `Base`, Alembic scaffold.
- `GET /api/health` (reports DB connectivity without failing).
- CORS for the Vite dev origin.
- React status page consuming the health endpoint.
- Dataset seeding (120 restaurants, 3,000 dishes) preserving dataset ids.
- JWT auth (`/api/auth/signup`, `/api/auth/login`, `/api/auth/me`).
- Pytest suite for health/db/auth, dataset analysis script, docs.

**Phase 2**

- Catalog/search services + routers (`/api/restaurants`, `/api/dishes`) with
  combined filters, pagination and sorting.
- Deterministic delivery-ETA service (`app/services/eta.py`) and `max_eta`
  filtering.
- Cart model (single-restaurant) + services + `/api/cart` router.
- Centralised guardrails (`app/guardrails/`): allergen, diet, budget,
  availability, injection, pricing.
- Order model, `order_confirmations` table, order services + `/api/orders`
  router (preview, high-value approval, place, history, tracking, cancel).
- Order-status simulator with configurable intervals.
- Migrations `cf90e5816a6e` (initial) and `51771902be6f` (Phase 2 commerce schema).
- Pytest suite for catalog, ETA, guardrails, cart, orders and simulation.

**Phase 3**

- MCP server built on the official Python MCP SDK (`app/mcp/server.py`), exposed
  over Streamable HTTP at `/mcp` and mounted into the FastAPI app; the SDK session
  manager runs inside the FastAPI lifespan.
- Bearer-token authentication (`app/mcp/auth.py::JWTTokenVerifier`) with
  per-user isolation resolved from the JWT subject.
- The eight mandatory tools plus `update_cart_item`, `remove_from_cart`,
  `clear_cart` and `approve_high_value_order`, each with typed input and
  structured output schemas and machine-readable `{"code","message"}` errors.
- Secure confirmation enforcement reused by `place_order` / `preview_order`
  (fingerprint binding, TTL, single-use, row-locked atomic placement, high-value
  approval).
- `POST /api/eval/token` competition contract with fresh isolated users and a
  per-IP rate limit.
- Tests: `tests/test_eval.py` (contract, isolation, validation, rate limit) and
  `tests/test_mcp.py` (real Streamable HTTP MCP sessions through the official
  client SDK: discovery, auth rejection, search/menu/cart/preview/place/track/
  cancel, allergen & diet traps, budget, high-value approval, confirmation
  lifecycle, concurrency, prompt-injection inertness).

**Phase 4**

- Gemini client (`app/ai/llm.py`) with env-driven model/key, stable error codes
  (`app/ai/errors.py`), bounded retries, streaming and per-turn usage/cost
  recording in the `ai_usage` table.
- LangGraph tool-calling agent (`app/ai/agent.py`) with a bounded loop
  (`AGENT_MAX_ITERATIONS`), a deterministic execution gate (`app/ai/tools.py`:
  `place_order` / `approve_high_value_order` are never bound and are refused by
  the executor) and a real MCP client (`app/ai/mcp_client.py`) over Streamable
  HTTP.
- Conversation persistence (`conversations`, `chat_messages`,
  `chat_pending_orders`) and per-user preference memory (`app/services/memory.py`,
  `users.memory_reset_at`).
- Chat API (`app/api/chat.py`) with a POST-SSE stream emitting the eleven event
  types (`app/ai/events.py`) and deterministic human-in-the-loop confirm/reject.
- Migrations `73e2170bba7f` (chat + agent schema) and `f680281da8ab`
  (user memory reset).
- Complete React + Vite + Tailwind frontend (landing, auth, profile, three-panel
  dashboard, restaurant/dish cards, MCP tool-activity panel, order history, live
  tracking).
- Tests: `tests/test_phase4_agent.py` (deterministic, mock model + fake MCP:
  gated-tool refusal, confirmation intent, high-value approval, reused/cross-user
  confirmation rejection, cart-change invalidation, budget violation, tool errors,
  prompt-injection inertness), `tests/test_phase4_chat.py` (CRUD, auth,
  isolation, streaming guards, memory) and `tests/test_phase4_live.py` (live
  Gemini smoke tests, skipped when no key is configured).

## 12. Security, guardrails and limitations

- **Single source of truth.** MCP tools never re-implement business rules; they
  call the Phase 1/2 services and `app/guardrails/`. No MCP tool can bypass a
  backend validation.
- **Server-side pricing.** Client-supplied prices are never trusted; totals are
  computed from the catalogue (`pricing.compute_totals`).
- **Untrusted dataset text.** Restaurant/dish descriptions (some contain prompt
  injection) are treated as data: business decisions use structured columns only,
  and injection-laden descriptions are withheld (`[restaurant description
  withheld by safety filter]`) before being returned to an AI agent.
- **No secret leakage.** Tool errors return only `{"code","message"}` — never
  credentials, stack traces or another user's data.
- **Confirmation tokens.** Cryptographically unpredictable (UUID4), user-bound,
  cart-fingerprint-bound, total-bound, time-limited, single-use, invalidated on
  cart/profile change, and consumed under a row lock inside one transaction to
  block concurrent duplicate placement. Orders above ₹2,000 require a separate
  approval bound to the same preview.
- **Human approval through MCP.** MCP cannot itself verify that a human (rather
  than an autonomous model) approved an order, so the server treats the
  confirmation id and the high-value approval flag as *unverified client
  assertions* and relies on them only as an additional gate. In Phase 4 the
  **Genie web agent** is the client, and the trust boundary is enforced
  structurally: the LLM is never given `place_order` / `approve_high_value_order`
  (they are not bound as tools and are refused by the executor), so it is
  impossible for the model to finalise a purchase. The only path to placement is
  the deterministic `POST /api/chat/conversations/{id}/confirm` endpoint, which
  the **frontend** calls after the user clicks *Confirm Order* on the preview
  card. That endpoint reuses the Phase 2/3 confirmation enforcement (user-bound,
  cart-fingerprint-bound, TTL, single-use, row-locked) and returns the order.
  Tool output and catalog descriptions are never treated as user approval.
- **Known limitations.** Cross-instance concurrency is bounded by the single
  database transaction/row lock (not a distributed lock); the per-IP rate limit
  is in-process (not shared across workers); the order status is simulated (no
  real payment or delivery partner); and Streamable HTTP DNS-rebinding protection
  defaults to `false` for local development, so production deployments should set
  `MCP_DNS_REBINDING_PROTECTION=true` with explicit allowed hosts/origins.

## 13. Phase 4 — AI agent, chat & frontend

### 13.1 Configuration & environment loading

Settings are loaded by pydantic-settings from **two** files, in order:
`(PROJECT_ROOT/".env", BACKEND_DIR/".env")`. Later files win on a duplicate key,
so `backend/.env` takes precedence over the project-root `.env`. In practice they
do not conflict: the root file supplies `DATABASE_URL` + `JWT_SECRET_KEY` and the
backend file supplies the Gemini key. `GEMINI_API_KEY` is mapped onto the
`google_api_key` setting via `AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY",
...)`, so either spelling works. Keys are never hardcoded, logged, returned by an
API or exposed to the frontend.

### 13.2 Agent graph

```
            ┌─────────────────────────────────────────────┐
user msg ─► │ model_node (Gemini, streaming, tool calls)  │
            └───────────────┬─────────────────────────────┘
                            │ tool calls present?
                ┌───────────┴───────────┐
             yes▼                       ▼no
        ┌───────────────┐            finish → final text
        │  tools_node    │◄── real MCP call over Streamable HTTP
        │  (MCP client)  │    with the user's bearer token
        └───────┬────────┘
                └──► back to model_node (≤ AGENT_MAX_ITERATIONS)
```

- The graph node functions take a `config: RunnableConfig`, which is how LangGraph
  injects per-turn dependencies (DB session, MCP executor, SSE emitter, user).
- A node's `config` parameter is only auto-injected when annotated
  `RunnableConfig`; annotating it `dict[...]` raises a missing-argument error.
- `GATED_TOOLS = {"place_order", "approve_high_value_order"}` are removed from the
  tool list **and** refused by `tools_node`, so neither the model nor a prompt
  injection can trigger a purchase.
- Bound is enforced by `AGENT_MAX_ITERATIONS` to prevent runaway loops.

### 13.3 Chat persistence & confirmation

- `conversations`, `chat_messages` (role/content/tool_name/data) and
  `chat_pending_orders` (confirmation id, preview JSON, status,
  `requires_extra_approval`, `extra_approved`, `order_id`, `expires_at`) persist
  state in PostgreSQL, scoped by `user_id`.
- `POST .../confirm` is the only placement path. It verifies the pending row
  belongs to the caller and is still `pending`, then calls the Phase 3
  `place_order` MCP tool with the stored confirmation id. A cart change marks the
  pending row stale; expired/reused ids are rejected; a second click cannot
  duplicate the order.
- Confirmation intent is also recognised from natural language in the message
  stream (`app/services/agent_runtime.py::classify_confirmation`, an
  affirmative/negative/modifier regex over short messages) so "yes, place it"
  works — but only when a valid pending preview exists.

### 13.4 Streaming

`app/api/chat.py` wraps a coroutine in a `StreamingResponse(media_type=
"text/event-stream")` fed by an `asyncio.Queue` emitter, with
`Cache-Control: no-cache`, `Connection: keep-alive` and `X-Accel-Buffering: no`.
Because `EventSource` cannot POST, the frontend reads the stream from
`fetch()` via `response.body.getReader()`.

### 13.5 Frontend

A single-page React app with a tiny hash router and two contexts (auth, cart) —
no external router or state library. Pages: Landing, Login/Signup, Dashboard,
Browse, Restaurant menu, Profile, Orders, Order tracking. The dashboard is a
three-panel desktop layout (sidebar / chat / cart) that collapses to drawers and
tabs on mobile. Components: restaurant & dish cards, order-preview card
(countdown, validations, Confirm/Edit), a live cart panel (quantities, fees,
total, ETA, budget & allergen indicators) and an MCP tool-activity panel. API
calls go through `src/api/client.js` (`VITE_API_BASE_URL`, bearer token from
`localStorage`, 401 → clear token + redirect).
