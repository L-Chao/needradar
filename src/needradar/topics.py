from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

type Source = Literal["github", "hackernews"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Subscription(Model):
    enabled: bool = True
    queries: list[Text] = Field(min_length=1, max_length=20)


class Collection(Model):
    lookback_days: int = Field(7, ge=1, le=3650)
    max_per_query: int = Field(10, ge=1, le=100)
    max_candidates: int = Field(20, ge=1, le=100)


class Analysis(Model):
    max_opportunities: int = Field(6, ge=1, le=20)
    language: Text = "zh-CN"


class Topic(Model):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    name: Text
    enabled: bool = True
    archived: bool = False
    description: str = ""
    audience: list[Text] = []
    exclude: list[Text] = []
    sources: dict[Source, Subscription]
    collection: Collection = Collection()
    analysis: Analysis = Analysis()

    @model_validator(mode="after")
    def active_sources(self) -> Self:
        if not any(s.enabled for s in self.sources.values()):
            raise ValueError("至少启用一个来源")
        if self.archived and self.enabled:
            raise ValueError("归档前请设置 enabled: false")
        return self

    @classmethod
    def load(cls, path: Path):
        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf8")))

    def dump(self):
        return yaml.safe_dump(self.model_dump(), allow_unicode=True, sort_keys=False)
