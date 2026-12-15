from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import router as auth_router
from app.api.operations import router as operations_router
from app.api.onboarding import router as onboarding_router
from app.api.kyc import router as kyc_router
from app.api.salary_account import router as salary_account_router
from app.api.wallets import router as wallets_router
from app.api.personal import router as personal_router
from app.api.rules import router as rules_router
from app.api.beneficiaries import router as beneficiaries_router
from app.api.split_history import router as history_router
from app.api.run_now import router as run_now_router
from app.api.dashboard import router as dashboard_router
from app.api.transactions import router as transactions_router
from app.api.notifications import router as notifications_router
from app.api.kora import router as kora_router
from app.api.monnify import router as monnify_router
from app.api.hepaid import router as hepaid_router
from app.hosted_mail import lifespan
from app.core.config import settings
from app.core.database import engine


app = FastAPI(
    lifespan=lifespan,
    title=settings.APP_NAME,
    description="PaySplit Automated Salary Distribution API",
    version="1.0.0"
)


app.include_router(hepaid_router)
app.include_router(monnify_router)
app.include_router(kora_router)
app.include_router(auth_router)
app.include_router(operations_router)
app.include_router(onboarding_router)
app.include_router(kyc_router)
app.include_router(salary_account_router)
app.include_router(wallets_router)
app.include_router(personal_router)
app.include_router(rules_router)
app.include_router(beneficiaries_router)
app.include_router(history_router)
app.include_router(run_now_router)
app.include_router(dashboard_router)
app.include_router(transactions_router)
app.include_router(notifications_router)


@app.get("/")
def root():
    return {
        "message": "Welcome to PaySplit API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/health/db")
def database_health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected"
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed"
        )
