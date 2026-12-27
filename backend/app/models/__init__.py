"""ORM models.

Importing this package registers every model on ``Base.metadata`` so that
Alembic autogenerate can see them.
"""

from app.db.base import Base
from app.models.cart import Cart, CartItem
from app.models.conversation import (
    CHAT_ROLES,
    PENDING_STATUSES,
    AiUsage,
    ChatMessage,
    ChatPendingOrder,
    Conversation,
)
from app.models.dish import Dish
from app.models.order import (
    ORDER_STATUSES,
    ORDER_TRANSITIONS,
    TERMINAL_STATUSES,
    Order,
    OrderConfirmation,
    OrderItem,
)
from app.models.restaurant import Restaurant
from app.models.user import User

__all__ = [
    "Base",
    "User",
    "Restaurant",
    "Dish",
    "Cart",
    "CartItem",
    "Order",
    "OrderItem",
    "OrderConfirmation",
    "ORDER_STATUSES",
    "ORDER_TRANSITIONS",
    "TERMINAL_STATUSES",
    "Conversation",
    "ChatMessage",
    "ChatPendingOrder",
    "AiUsage",
    "CHAT_ROLES",
    "PENDING_STATUSES",
]
