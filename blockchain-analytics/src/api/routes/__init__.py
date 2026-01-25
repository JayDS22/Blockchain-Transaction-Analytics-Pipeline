"""API route modules."""
from src.api.routes.transactions import router as transactions_router
from src.api.routes.wallets import router as wallets_router
from src.api.routes.analytics import router as analytics_router
from src.api.routes.ml import router as ml_router
__all__ = ["transactions_router", "wallets_router", "analytics_router", "ml_router"]
