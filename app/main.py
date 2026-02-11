import os
from fastapi import FastAPI
from dotenv import load_dotenv

from app.tools.db import run_safe_sql

load_dotenv()

app = FastAPI(title="BankOps Copilot")

DATABASE_URL = os.getenv("DATABASE_URL", "")

@app.get("/")
def root():
    return {"status": "ok", "service": "BankOps Copilot"}

@app.get("/test-sql")
def test_sql():
    return run_safe_sql(DATABASE_URL, "SELECT COUNT(*) AS tx_count FROM transactions;")
