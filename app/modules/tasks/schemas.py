from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

from app.modules.tasks.models import TaskStatus

TITLE_MAX = 255
DESCRIPTION_MAX = 2000


class ApiModel(BaseModel):
    """Camel-case JSON on the wire, snake_case in Python."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class TaskInput(ApiModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("title", "description", check_fields=False)
    @classmethod
    def _reject_null_character(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("must not contain null characters")
        return value


class CreateTaskSchema(TaskInput):
    title: str = Field(..., min_length=1, max_length=TITLE_MAX)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX)
    status: TaskStatus = TaskStatus.PENDING
    priority: int = Field(default=0, ge=0, le=10)


class UpdateTaskSchema(TaskInput):
    title: str | None = Field(None, min_length=1, max_length=TITLE_MAX)
    description: str | None = Field(None, max_length=DESCRIPTION_MAX)
    status: TaskStatus | None = None
    priority: int | None = Field(None, ge=0, le=10)

    @field_validator("title", "status", "priority")
    @classmethod
    def _not_null(cls, value: object) -> object:
        # Omit a field to leave it unchanged; only description may be cleared with null.
        if value is None:
            raise ValueError("must not be null")
        return value


class TaskResponse(ApiModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str | None
    status: TaskStatus
    priority: int
    created_at: datetime
    updated_at: datetime


class PaginationMeta(ApiModel):
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1, le=100)


class TaskListResponse(BaseModel):
    data: list[TaskResponse]
    meta: PaginationMeta
