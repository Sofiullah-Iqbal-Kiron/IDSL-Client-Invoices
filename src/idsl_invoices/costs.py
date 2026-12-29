"""Internal IDSL expenses. These values never enter a customer invoice specification."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .currency import to_decimal
from .storage import read_object

COST_FILE = "idsl-costs.private.json"


@dataclass(frozen=True)
class CostItem:
    description: str
    amount: Decimal

    def __post_init__(self):
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("Enter a description for each cost.")
        amount = to_decimal(self.amount, field_name="cost")
        if Decimal(str(self.amount)) < 0:
            raise ValueError("A cost cannot be negative.")
        object.__setattr__(self, "description", self.description.strip())
        object.__setattr__(self, "amount", amount)


@dataclass(frozen=True)
class Costs:
    items: tuple[CostItem, ...] = ()

    @classmethod
    def from_dict(cls, data: dict) -> Costs:
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise TypeError("Expected an object with an items array.")
        items = []
        for item in data["items"]:
            if not isinstance(item, dict) or "description" not in item or "amount" not in item:
                raise ValueError("Each cost requires a description and amount.")
            items.append(CostItem(item["description"], item["amount"]))
        return cls(tuple(items))

    def as_dict(self) -> dict:
        return {
            "items": [{"description": item.description, "amount": str(item.amount)} for item in self.items]
        }

    @property
    def total(self) -> Decimal | None:
        return sum((item.amount for item in self.items), Decimal(0)) if self.items else None


def read_costs(outs: Path) -> dict[str, Costs]:
    path = outs / COST_FILE
    if path.is_symlink():
        raise ValueError("Linked cost files cannot be used.")
    if not path.exists():
        return {}
    try:
        return {key: Costs.from_dict(value) for key, value in read_object(path).items()}
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise ValueError(f"Could not read {COST_FILE}. Repair it before changing costs.") from exc


def cost_key(folder: Path) -> str:
    return f"{folder.parent.name}/{folder.name}"


@dataclass(frozen=True)
class Profit:
    cost: Decimal
    billed_profit: Decimal
    collected_profit: Decimal

    @classmethod
    def calculate(cls, costs: Costs, billed: Decimal, collected: Decimal) -> Profit | None:
        total = costs.total
        return None if total is None else cls(total, billed - total, collected - total)

    def amounts(self) -> tuple[Decimal, Decimal, Decimal]:
        return self.cost, self.billed_profit, self.collected_profit
