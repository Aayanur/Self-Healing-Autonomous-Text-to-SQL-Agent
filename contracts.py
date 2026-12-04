"""Pydantic contracts shared by the LLM and the agent workflow."""

from typing import Any, Literal

try:
    from pydantic import BaseModel, ConfigDict, Field
except ImportError:  # Allows legacy parser tests to run before pip install.
    class _FieldSpec:
        def __init__(self, default=..., default_factory=None):
            self.default = default
            self.default_factory = default_factory

    def Field(default=..., *, default_factory=None, **_kwargs):
        return _FieldSpec(default, default_factory)

    def ConfigDict(**kwargs):
        return kwargs

    class BaseModel:
        """Small compatibility shim; production uses the real Pydantic class."""

        def __init__(self, **values):
            for name in self.__class__.__annotations__:
                default = getattr(self.__class__, name, ...)
                if isinstance(default, _FieldSpec):
                    if default.default_factory is not None:
                        default = default.default_factory()
                    else:
                        default = default.default
                if name in values:
                    value = values[name]
                elif default is not ...:
                    value = default
                else:
                    raise ValueError(f"Missing required field: {name}")
                setattr(self, name, value)

        @classmethod
        def model_validate(cls, value):
            return cls(**value)

        def model_dump(self, mode=None):
            def dump(value):
                if isinstance(value, list):
                    return [dump(item) for item in value]
                if isinstance(value, BaseModel):
                    return {key: dump(val) for key, val in vars(value).items()}
                return value
            return {key: dump(value) for key, value in vars(self).items()}


class SQLGeneration(BaseModel):
    """The only model output accepted as an executable query."""

    model_config = ConfigDict(extra="ignore")

    sql: str = Field(min_length=1, description="One PostgreSQL read-only query")
    explanation: str = Field(default="", description="Short explanation of the query")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class RepairAttempt(BaseModel):
    attempt: int
    failed_sql: str = ""
    error: str


class AgentResponse(BaseModel):
    """Stable JSON-shaped response returned to the UI or an API caller."""

    model_config = ConfigDict(extra="ignore")

    question: str
    status: Literal["success", "error"]
    sql: str | None = None
    explanation: str = ""
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    attempts: int = 0
    retries: int = 0
    error: str | None = None
    repair_history: list[RepairAttempt] = Field(default_factory=list)
