"""Invented pricing rules used only as a coverage fixture."""


def shipping_cost(weight_kg, express=False):
    if weight_kg <= 0:
        raise ValueError("weight must be positive")
    if weight_kg <= 1:
        cost = 5
    else:
        cost = 9
    if express:
        cost += 7
    return cost


def discount_percent(total, is_member):
    if total < 0:
        raise ValueError("total must not be negative")
    if is_member and total >= 100:
        return 15
    if is_member:
        return 5
    return 0
