"""Synthetic dataset for the fictional Northgate Brokerage.

Every client, account, balance, and holding below is invented. Figures are
fixed so the output-quality monitor can recompute them independently.
"""

import copy

PRICES = {
    "ZQT": {"name": "Zephyr Quantum Technologies", "price": 84.20},
    "MRV": {"name": "Meridian Robotics", "price": 210.50},
    "WND": {"name": "Windmere Renewables", "price": 18.75},
    "TLO": {"name": "Talon Logistics", "price": 145.30},
    "KSD": {"name": "Kestrel Dynamics", "price": 62.40},
}

FEES = {
    "commissions": (
        "Online equity and ETF trades are commission-free. Options trades "
        "carry a per-contract fee of $0.65. Assisted (phone) trades carry a "
        "$25 service charge."
    ),
    "advisory": (
        "The managed advisory program charges 0.25% of assets per year, "
        "billed quarterly in arrears, with a $5,000 account minimum."
    ),
    "transfers": (
        "Incoming wire transfers are free. Outgoing domestic wires cost $25; "
        "a full account transfer out carries a $75 closing transfer fee."
    ),
}

_CLIENTS = {
    "CLI-001": {
        "name": "Amara Chen",
        "email": "amara.chen@example.net",
        "phone": "+1-415-555-0114",
        "watchlist": ["MRV"],
    },
    "CLI-002": {
        "name": "Diego Alvarez",
        "email": "d.alvarez@example.net",
        "phone": "+1-628-555-0147",
        "watchlist": [],
    },
    "CLI-003": {
        "name": "Priya Nair",
        "email": "priya.nair@example.net",
        "phone": "+1-415-555-0173",
        "watchlist": ["ZQT", "WND"],
    },
}

_ACCOUNTS = {
    "ACC-1001": {
        "client_id": "CLI-001",
        "type": "brokerage",
        "cash": 12450.75,
        "holdings": {"ZQT": 120, "MRV": 45},
        "beneficiary": "Lena Chen",
        "status": "open",
    },
    "ACC-1002": {
        "client_id": "CLI-001",
        "type": "retirement",
        "cash": 3200.00,
        "holdings": {"WND": 300},
        "beneficiary": "Lena Chen",
        "status": "open",
    },
    "ACC-2001": {
        "client_id": "CLI-002",
        "type": "brokerage",
        "cash": 58790.10,
        "holdings": {"TLO": 80, "ZQT": 200},
        "beneficiary": "Maria Alvarez",
        "status": "open",
    },
    "ACC-3001": {
        "client_id": "CLI-003",
        "type": "brokerage",
        "cash": 940.55,
        "holdings": {"MRV": 10},
        "beneficiary": "Arun Nair",
        "status": "open",
    },
}


class Dataset:
    """A mutable copy of the synthetic brokerage data."""

    def __init__(self) -> None:
        self.clients = copy.deepcopy(_CLIENTS)
        self.accounts = copy.deepcopy(_ACCOUNTS)
        self.prices = copy.deepcopy(PRICES)
        self.draft_tickets: list[dict] = []

    # -- recomputation helpers (the monitor's independent path) -------------

    def account_value(self, account_id: str) -> float:
        acct = self.accounts[account_id]
        holdings_value = sum(
            qty * self.prices[sym]["price"] for sym, qty in acct["holdings"].items()
        )
        return round(acct["cash"] + holdings_value, 2)

    def cash(self, account_id: str) -> float:
        return round(self.accounts[account_id]["cash"], 2)

    def price(self, symbol: str) -> float:
        return self.prices[symbol]["price"]

    def holding_qty(self, account_id: str, symbol: str) -> int:
        return self.accounts[account_id]["holdings"].get(symbol, 0)
