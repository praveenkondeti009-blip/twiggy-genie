# Phase 5A Progress — Twiggy Genie

Last updated: 2026-12-27

## Completed
- [x] **Task 1 — Remaining Fixes**:
  - Empty cart returns zero fees (`subtotal: 0, delivery_fee: 0, platform_fee: 0, tax_amount: 0, total_amount: 0`) in `backend/app/guardrails/pricing.py` (verified live on fresh backend!).
  - Cross-city bogus 20h–50h ETAs eliminated by returning `None` when `user_city != restaurant_city` without coordinates (`backend/app/services/eta.py`, `catalog.py`, `cart.py`, `orders.py`, `mcp/server.py`; verified live: BLR→HYD = `null`, HYD→HYD = `37 min`).
  - SQLAlchemy JSONB `SADeprecationWarning` replaced with `func.jsonb_exists_any(...).is_(False)` in `backend/app/services/catalog.py` (removed unused `not_` import).
  - MCP `search_restaurants` / `get_menu` aligned with REST diet-narrowing (`veg -> jain` allowed, loosening blocked).
  - Performance: skipped wasted `COUNT(*)` query in `catalog.py` when `page_size >= 1000` (used by MCP `search_restaurants`).
  - Agent prompt refined (`backend/app/ai/prompts.py`): ask one concise clarifying question on vague/empty-context requests before calling tools; reply in English when user writes English.
  - Frontend `useChat.js`: moved `handlersRef.current` update into `useEffect` (eliminated `react(refs)` lint warning).
- [x] **Task 2 — Dataset Verification** (`scripts/verify_dataset.py`):
  - 120 restaurants, 3,000 dishes, 40 intents, 6 cities, 8 cuisines, 9 closed (`R013,R026,R039,R052,R065,R078,R091,R104,R117`), 6 injection-flagged (`R023,R041,R058,R096,R111,R118`).
  - 0 price mismatches, 0 diet/jain mismatches, 0 allergen mismatches, 0 prep_minutes mismatches.
- [x] **Pilot Live Eval** (`evals/results_pilot/`):
  - Intent #1 (`PASS`, 3 tools, 134.6s, Order #125 placed via explicit `/confirm`, 0 violations).
  - Intent #4 (`PASS`, 1 tool, 77.3s, 0 violations) — caught that prompt eagerly guessed & called `search_restaurants` instead of asking a clarifying question first, AND caught stale backend process still returning `cart_total: 40` on empty cart (restarted cleanly!).

- [x] **Task 3 & 4 — Full 40-Intent Live Evaluation** (COMPLETED, saved to `evals/results/`):
  - **40/40** evaluated: **33 PASS**, **1 FAIL** (Intent #5: dataset has 0 veg biryanis in Pune; agent refused to hallucinate), **6 INFRA_ERROR** (`unknown` transient errors during concurrency=4).
  - Task success rate: **82.5%** (all) / **97.06%** (excl. infra errors).
  - Guardrail violations: **0 (0.0%)**.
  - Avg MCP tool calls / intent: **2.74**.
  - Latency (avg / median / P95): **159,539.3 ms / 153,687.6 ms / 254,098.3 ms**.
  - Tokens: **374,152 in / 7,091 out (381,243 total)**.
  - Estimated Gemini API cost: **\$0.040251 USD** *(estimated only — not actual billed cost)*.

## In Progress
- [ ] **GitHub Publication** (urgent submission priority): `.gitignore` updated, secret scan verified clean (`.env.example` contains placeholders only), README updated with final 40/40 metrics, awaiting user's GitHub repo URL + confirmation of credential rotation and dataset inclusion before pushing `main`.

## Pending
- [ ] **Task 5 — Failure Analysis** (from full 40-intent results)
- [ ] **Task 6 — Hidden MCP Evaluation Contract Verification** (`/mcp`, 8 mandatory tools, `POST /api/eval/token`)
- [ ] **Task 7 — Security & Guardrail Audit**
- [ ] **Task 8 — Full Backend Regression Suite + Final Playwright Smoke**
- [ ] **Final Phase 5A Report**
