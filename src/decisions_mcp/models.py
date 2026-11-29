"""Provider-neutral request models for the `decide` tool (OpenAI vocabulary)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

NAME_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Choice(_Strict):
    value: str = Field(min_length=1, description="The option's value, returned as the answer if chosen.")
    description: str | None = Field(default=None, description="One line saying when this option applies.")


class Level(_Strict):
    label: str = Field(min_length=1, description="The level's label.")
    description: str | None = Field(default=None, description="One line saying what this level means.")


class _QuestionBase(_Strict):
    name: str = Field(pattern=NAME_PATTERN, description="Unique identifier; answers are keyed by it.")
    instructions: str = Field(min_length=1, description="One specific question or condition to evaluate.")


class PredicateQuestion(_QuestionBase):
    """Yes/no: returns the probability that the condition holds."""

    type: Literal["predicate"]


class ChoiceQuestion(_QuestionBase):
    """Pick exactly one of the given options."""

    type: Literal["choice"]
    choices: list[Choice] = Field(min_length=2, description="Mutually exclusive options that cover the space.")

    @field_validator("choices")
    @classmethod
    def _unique_values(cls, v: list[Choice]) -> list[Choice]:
        if len({c.value for c in v}) != len(v):
            raise ValueError("choice values must be unique")
        return v


class ScoreQuestion(_QuestionBase):
    """Place the evidence on an ordered scale."""

    type: Literal["score"]
    levels: list[Level] = Field(min_length=2, max_length=10, description="2-10 levels ordered from low to high.")

    @field_validator("levels")
    @classmethod
    def _unique_labels(cls, v: list[Level]) -> list[Level]:
        if len({lv.label for lv in v}) != len(v):
            raise ValueError("level labels must be unique")
        return v


Question = Annotated[PredicateQuestion | ChoiceQuestion | ScoreQuestion, Field(discriminator="type")]


class DecideRequest(_Strict):
    evidence: StrictStr | dict[str, Any] = Field(
        description="Everything the decision depends on: plain text or a JSON object."
    )
    questions: list[Question] = Field(min_length=1, max_length=400, description="1-400 questions about the evidence.")

    @field_validator("questions")
    @classmethod
    def _unique_names(cls, v: list[Any]) -> list[Any]:
        names = [q.name for q in v]
        if len(set(names)) != len(names):
            raise ValueError("question names must be unique")
        return v
