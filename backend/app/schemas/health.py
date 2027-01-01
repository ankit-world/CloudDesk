"""Health responses (docs/API_CONTRACT.md section 3)."""

from typing import Literal

from pydantic import BaseModel


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class DependencyCheck(BaseModel):
    ok: bool
    detail: str


class ReadinessChecks(BaseModel):
    database: DependencyCheck
    redis: DependencyCheck
    vector_store: DependencyCheck
    llm: DependencyCheck


class Readiness(BaseModel):
    status: Literal["ready", "degraded"]
    checks: ReadinessChecks
