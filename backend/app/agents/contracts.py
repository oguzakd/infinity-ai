from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolResult(BaseModel):
    success: bool
    data: dict[str, Any] = Field(default_factory=dict)
    source: str
    integration_mode: Literal["SIMULATED", "REAL", "DISABLED", "NOT_CONFIGURED", "LOCAL"]
    error: dict[str, str] | None = None
