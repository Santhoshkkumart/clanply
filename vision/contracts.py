"""Validated observations and suggestions; no executable tools."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class HandCard(Record):
    slot: int = Field(ge=1, le=4)
    card: str | None
    confidence: Literal["low", "medium", "high"]
    playable: bool


class Troop(Record):
    name: str = Field(max_length=80)
    lane: Literal["left", "right", "middle", "unknown"]
    position: str = Field(max_length=120)
    confidence: Literal["low", "medium", "high"]


class Observation(Record):
    battle_active: bool
    elixir: int | None = Field(ge=0, le=10)
    hand: list[HandCard] = Field(min_length=4, max_length=4)
    enemy_troops: list[Troop] = Field(max_length=20)
    friendly_troops: list[Troop] = Field(max_length=20)
    battle_situation: str = Field(max_length=240)

    @model_validator(mode="after")
    def unique_slots(self):
        if sorted(card.slot for card in self.hand) != [1, 2, 3, 4]:
            raise ValueError("Provide exactly one entry per hand slot")
        self.hand.sort(key=lambda card: card.slot)
        return self


class Move(Record):
    slot: int = Field(ge=1, le=4)
    card: str = Field(min_length=1, max_length=80)
    location: Literal["middle", "left_bridge", "right_bridge", "left_lane", "right_lane", "back_left", "back_right"]
    reason: str = Field(max_length=240)
    confidence: Literal["low", "medium", "high"]


class Plan(Record):
    recommendation: Move | None
    reason: str = Field(max_length=240)
