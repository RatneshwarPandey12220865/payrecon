from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    auth,
    discrepancies,
    notifications,
    organizations,
    reconciliation,
    reports,
    statements,
    transactions,
)

api_router = APIRouter()
for module in (auth, organizations, statements, reconciliation, transactions, discrepancies, analytics, reports,
               notifications):
    api_router.include_router(module.router)
