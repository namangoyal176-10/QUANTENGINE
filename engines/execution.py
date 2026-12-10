"""Synthetic price-time matching with integer price ticks."""

from collections import defaultdict, deque
from dataclasses import dataclass
from heapq import heappop, heappush
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ExchangeCommand(BaseModel):
    command: Literal["limit", "market", "cancel"]
    id: str = Field(min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$")
    side: Literal["buy", "sell"] | None = None
    quantity: int | None = Field(default=None, gt=0, le=100000)
    ticks: int | None = Field(default=None, gt=0, le=100000000)

    @model_validator(mode="after")
    def validate_order(self):
        if self.command == "cancel":
            if self.side is not None or self.quantity is not None or self.ticks is not None:
                raise ValueError("Cancellation accepts only an order ID")
        elif self.side is None or self.quantity is None or ((self.ticks is not None) != (self.command == "limit")):
            raise ValueError("Supply side and quantity, with ticks for limit orders only")
        return self


@dataclass
class Order:
    id: str
    side: str
    remaining: int
    price: int | None


class Book:
    def __init__(self, side):
        self.side = side
        self.levels = defaultdict(deque)
        self.heap = []

    def add(self, order):
        index = -order.price if self.side == "buy" else order.price
        if index not in self.levels:
            heappush(self.heap, index)
        self.levels[index].append(order)

    def best(self):
        while self.heap:
            index = self.heap[0]
            queue = self.levels[index]
            while queue and queue[0].remaining == 0:
                queue.popleft()
            if queue:
                return queue[0]
            heappop(self.heap)
            del self.levels[index]
        return None

    def visible(self):
        return [
            {"id": order.id, "ticks": order.price, "quantity": order.remaining}
            for index in sorted(self.levels)
            for order in self.levels[index]
            if order.remaining
        ]


def match(commands):
    books = {side: Book(side) for side in ("buy", "sell")}
    placed = {}
    events = []
    for command in commands:
        if command.command == "cancel":
            order = placed.get(command.id)
            if order is None or not order.remaining:
                events.append({"type": "rejected", "id": command.id, "reason": "No working order"})
            else:
                events.append({"type": "cancelled", "id": order.id, "quantity": order.remaining})
                order.remaining = 0
            continue
        if command.id in placed:
            events.append({"type": "rejected", "id": command.id, "reason": "Duplicate order ID"})
            continue
        order = Order(command.id, command.side, command.quantity, command.ticks)
        placed[order.id] = order
        contra = books["sell" if order.side == "buy" else "buy"]
        while order.remaining and (maker := contra.best()):
            within = order.price is None or (
                maker.price <= order.price if order.side == "buy" else maker.price >= order.price
            )
            if not within:
                break
            filled = min(order.remaining, maker.remaining)
            order.remaining -= filled
            maker.remaining -= filled
            events.append(
                {"type": "fill", "maker": maker.id, "taker": order.id, "ticks": maker.price, "quantity": filled}
            )
        if order.remaining and order.price is not None:
            books[order.side].add(order)
            events.append({"type": "resting", "id": order.id, "quantity": order.remaining})
        elif order.remaining:
            events.append({"type": "unfilled", "id": order.id, "quantity": order.remaining})
            order.remaining = 0
    return {
        "bids": books["buy"].visible(),
        "asks": books["sell"].visible(),
        "events": events,
        "source": "Synthetic exchange; integer paise ticks",
    }
