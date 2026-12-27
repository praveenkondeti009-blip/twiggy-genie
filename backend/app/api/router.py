"""Aggregate API router.

Phase 2 routers (restaurants, cart, orders), the Phase 3 evaluation-token
endpoint and the Phase 4 chat/agent endpoints register here. The MCP server is
mounted separately on the app.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api import auth, cart, chat, eval as eval_api, health, orders, restaurants

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(eval_api.router)
api_router.include_router(restaurants.router)
api_router.include_router(cart.router)
api_router.include_router(orders.router)
api_router.include_router(chat.router)
