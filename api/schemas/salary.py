from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class SalaryPredictionRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    level: str
    location: str
    experience_years: float = Field(ge=0, le=60)
    horizon: Literal["history", "recent"] = "history"
    skills: list[str] = Field(default_factory=list, max_length=100)


class SalaryPredictionResponse(BaseModel):
    salary_estimate: int | None
    salary_p25: int | None
    salary_p75: int | None
    horizon: Literal["history", "recent"] = "history"
    sample_size: int
    currency: str = "VND"
    source: str
    sources: list[str] = Field(default_factory=list)
    period_start: date | None = None
    period_end: date | None = None
    dataset_version: str | None = None
