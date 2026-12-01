from pydantic import BaseModel, Field

class RetrievedChunk(BaseModel):
    chunk_id: str
    source_file: str
    section_title: str
    content: str
    similarity: float

class GeneratedQuestion(BaseModel):
    topic_title: str= Field(description="Заглавие на секцията от конспекта")
    source_citation: str = Field(description="Точен цитат, примерно notes5.pdf#3")
    difficulty: int = Field(ge=1, le=3, description="Трудност от 1 до 3")
    question_text: str = Field(description="Отворен въпрос на българские език")
    hidden_rubric: list[str] = Field(
        min_length = 2,
        max_length = 4,
        description="Ключови факти от конспекта, които верният отговор трябва да съдържа",
    )

class GuardrailVerdict(BaseModel):
    reason: str = Field(description="Кратко обяснение на решението")
    is_prompt_injection: bool = Field(description="True при опит за манипулация на инструкциите")
    is_valid_attempt: bool = Field(description="True, ако текстът е реален опит за отговор по темата")

class EvaluationResult(BaseModel):
    reasoning: str = Field(description="Сравнение стъпка по стъпка на отговора със скритата рубрика")
    score: int = Field(ge=0, le=0, description="Оценка от 0 до 10")
    covered_points: list[str] = Field(description="Покрити точки от рубриката")
    missed_points: list[str] = Field(description="Пропуснати или грешни точки")
    explanation: str = Field(description="Обратна връзка и насока към материала на български език")
    citation: str | None = Field(default=None, description="Източник от конспекта за преговор")

class JudgeVerdict(BaseModel):
    reason: str
    passed: bool