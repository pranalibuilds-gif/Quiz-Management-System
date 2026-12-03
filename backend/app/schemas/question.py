from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import Difficulty


def _validate_correct_option_count(options: list["OptionCreate | OptionUpdate"]) -> None:
    if len(options) < 2:
        raise ValueError("A question must have at least two options.")
    if sum(option.is_correct for option in options) != 1:
        raise ValueError("Exactly one option must be marked correct.")


class OptionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    option_text: str = Field(min_length=1, max_length=2000)
    is_correct: bool


class OptionUpdate(OptionCreate):
    id: UUID | None = None


class OptionAdminOut(BaseModel):
    id: UUID
    option_text: str
    is_correct: bool
    order_index: int


class OptionStudentOut(BaseModel):
    id: UUID
    option_text: str
    order_index: int


class QuestionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question_text: str = Field(min_length=1, max_length=10000)
    marks: int = Field(ge=1)
    explanation: str | None = Field(default=None, max_length=10000)
    difficulty: Difficulty = Difficulty.MEDIUM
    options: list[OptionCreate] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_options(self) -> "QuestionCreate":
        _validate_correct_option_count(self.options)
        return self


class QuestionUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question_text: str | None = Field(default=None, min_length=1, max_length=10000)
    marks: int | None = Field(default=None, ge=1)
    explanation: str | None = Field(default=None, max_length=10000)
    difficulty: Difficulty | None = None
    options: list[OptionUpdate] | None = Field(default=None, min_length=2)

    @model_validator(mode="after")
    def validate_options(self) -> "QuestionUpdate":
        if "question_text" in self.model_fields_set and self.question_text is None:
            raise ValueError("Question text cannot be null.")
        if "marks" in self.model_fields_set and self.marks is None:
            raise ValueError("Question marks cannot be null.")
        if "difficulty" in self.model_fields_set and self.difficulty is None:
            raise ValueError("Question difficulty cannot be null.")
        if "options" in self.model_fields_set and self.options is None:
            raise ValueError("Question options cannot be null.")
        if self.options is not None:
            _validate_correct_option_count(self.options)
            option_ids = [option.id for option in self.options if option.id is not None]
            if len(option_ids) != len(set(option_ids)):
                raise ValueError("An option may only appear once.")
        return self


class QuestionAdminOut(BaseModel):
    id: UUID
    question_text: str
    marks: int
    explanation: str | None
    difficulty: Difficulty
    order_index: int
    options: list[OptionAdminOut]


class QuestionStudentOut(BaseModel):
    id: UUID
    question_text: str
    marks: int
    difficulty: Difficulty
    order_index: int
    options: list[OptionStudentOut]
