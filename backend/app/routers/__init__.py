from app.routers.audit_analytics import router as audit_analytics_router
from app.routers.demo import router as demo_router
from app.routers.portfolio import router as portfolio_router
from app.routers.salary import router as salary_router
from app.routers.us_epf import router as us_epf_router
from app.routers.users_ingest import router as users_ingest_router
from app.routers.wealth_planning import router as wealth_planning_router

ALL_ROUTERS = (
    demo_router,
    users_ingest_router,
    portfolio_router,
    audit_analytics_router,
    us_epf_router,
    wealth_planning_router,
    salary_router,
)
