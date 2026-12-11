"""Preview only. The caller supplies rules for one user and confirmed funds."""
from dataclasses import dataclass
from datetime import datetime

MAX_KOBO = 2**63 - 1


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Expected an integer between {low} and {high}")


@dataclass(frozen=True)
class Rule:
    destination: str  # Stable key such as wallet:<uuid> or beneficiary:<uuid>
    priority: int
    created_at: datetime
    fixed_kobo: int | None = None
    basis_points: int | None = None  # 100 bp = 1%
    active: bool = True

    def __post_init__(self):
        integer(self.priority, 1, 10)
        if not self.destination.strip() or type(self.active) is not bool:
            raise ValueError("Invalid destination or active flag")
        if self.created_at.utcoffset() is None:
            raise ValueError("Creation time must include a timezone")
        if (self.fixed_kobo is None) == (self.basis_points is None):
            raise ValueError("Choose one allocation method")
        if self.fixed_kobo is not None:
            integer(self.fixed_kobo, 1, MAX_KOBO)
        else:
            integer(self.basis_points, 1, 10000)

    def requested(self, salary):
        if self.fixed_kobo is not None:
            return self.fixed_kobo
        return salary * self.basis_points // 10000


@dataclass(frozen=True)
class Allocation:
    destination: str
    requested_kobo: int
    available_before_kobo: int
    planned_kobo: int
    status: str


@dataclass(frozen=True)
class Preview:
    allocations: tuple[Allocation, ...]
    remaining_kobo: int


def preview(salary_kobo, rules, *, available_kobo=None):
    """Use original salary for percentages and cap spending at eligible funds."""
    integer(salary_kobo, 1, MAX_KOBO)
    left = salary_kobo if available_kobo is None else available_kobo
    integer(left, 0, salary_kobo)
    rows = []
    seen = set()
    for rule in sorted(rules, key=lambda r: (r.priority, r.created_at, r.destination)):
        if rule.destination in seen:
            raise ValueError("Only one rule per destination")
        seen.add(rule.destination)
        if not rule.active:
            continue
        amount = rule.requested(salary_kobo)
        if amount == 0:
            status = "skipped_below_one_kobo"
        elif amount > left:
            status = "skipped_insufficient_funds"
        else:
            status = "planned"
        planned = amount if status == "planned" else 0
        rows.append(Allocation(rule.destination, amount, left, planned, status))
        left -= planned
    return Preview(tuple(rows), left)


def validate_budget(expected_salary_kobo, rules):
    """Reject over-allocation at setup. Actual pay may later be smaller."""
    plan = preview(expected_salary_kobo, rules)
    if sum(row.requested_kobo for row in plan.allocations) > expected_salary_kobo:
        raise ValueError("Planned amounts exceed expected salary")
