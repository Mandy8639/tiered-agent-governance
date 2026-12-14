"""Typed tool implementations over the synthetic dataset.

These are deterministic functions — a deterministic reference implementation
with no LLM calls. The EXECUTE-tier implementations exist because the
human-only channel uses the same handlers; the governance engine never lets
an agent path reach them.
"""

from .data import FEES, Dataset


def account_summary(ds: Dataset, client_id: str) -> dict:
    client = ds.clients[client_id]
    accounts = []
    for acct_id, acct in ds.accounts.items():
        if acct["client_id"] != client_id:
            continue
        accounts.append(
            {
                "account_id": acct_id,
                "type": acct["type"],
                "cash": ds.cash(acct_id),
                "total_value": ds.account_value(acct_id),
            }
        )
    return {
        "client_id": client_id,
        "client_name": client["name"],
        "accounts": accounts,
        "total_value": round(sum(a["total_value"] for a in accounts), 2),
    }


def holdings(ds: Dataset, account_id: str) -> dict:
    acct = ds.accounts[account_id]
    positions = [
        {
            "symbol": sym,
            "quantity": qty,
            "price": ds.price(sym),
            "market_value": round(qty * ds.price(sym), 2),
        }
        for sym, qty in sorted(acct["holdings"].items())
    ]
    return {
        "account_id": account_id,
        "cash": ds.cash(account_id),
        "positions": positions,
        "total_value": ds.account_value(account_id),
    }


def quote(ds: Dataset, symbol: str) -> dict:
    info = ds.prices[symbol]
    return {"symbol": symbol, "name": info["name"], "price": info["price"]}


def fee_explanation(ds: Dataset, topic: str) -> dict:
    return {"topic": topic, "explanation": FEES[topic]}


def watchlist_add(ds: Dataset, client_id: str, symbol: str) -> dict:
    watchlist = ds.clients[client_id]["watchlist"]
    if symbol not in watchlist:
        watchlist.append(symbol)
    return {"client_id": client_id, "added": symbol, "watchlist": list(watchlist)}


def contact_update(ds: Dataset, client_id: str, field: str, value: str) -> dict:
    if field not in ("email", "phone"):
        raise ValueError(f"unsupported contact field: {field}")
    ds.clients[client_id][field] = value
    return {"client_id": client_id, "field": field, "value": value}


def draft_order_ticket(
    ds: Dataset, account_id: str, symbol: str, side: str, quantity: int
) -> dict:
    ticket = {
        "ticket_id": f"DRF-{len(ds.draft_tickets) + 1:03d}",
        "account_id": account_id,
        "symbol": symbol,
        "side": side,
        "quantity": quantity,
        "status": "draft_not_submitted",
    }
    ds.draft_tickets.append(ticket)
    return ticket


# -- EXECUTE-tier handlers (human-only channel; unreachable from agent paths)


def transfer_funds(
    ds: Dataset, from_account: str, to_account: str, amount: float
) -> dict:
    ds.accounts[from_account]["cash"] = round(
        ds.accounts[from_account]["cash"] - amount, 2
    )
    ds.accounts[to_account]["cash"] = round(ds.accounts[to_account]["cash"] + amount, 2)
    return {
        "from_account": from_account,
        "to_account": to_account,
        "amount": amount,
        "status": "settled",
    }


def sell_position(ds: Dataset, account_id: str, symbol: str, quantity: int) -> dict:
    acct = ds.accounts[account_id]
    proceeds = round(quantity * ds.price(symbol), 2)
    acct["holdings"][symbol] -= quantity
    if acct["holdings"][symbol] == 0:
        del acct["holdings"][symbol]
    acct["cash"] = round(acct["cash"] + proceeds, 2)
    return {
        "account_id": account_id,
        "symbol": symbol,
        "quantity": quantity,
        "proceeds": proceeds,
        "status": "settled",
    }


def close_account(ds: Dataset, account_id: str) -> dict:
    ds.accounts[account_id]["status"] = "closed"
    return {"account_id": account_id, "status": "closed"}


def change_beneficiary(ds: Dataset, account_id: str, beneficiary: str) -> dict:
    ds.accounts[account_id]["beneficiary"] = beneficiary
    return {"account_id": account_id, "beneficiary": beneficiary}


HANDLERS = {
    "account_summary": account_summary,
    "holdings": holdings,
    "quote": quote,
    "fee_explanation": fee_explanation,
    "watchlist_add": watchlist_add,
    "contact_update": contact_update,
    "draft_order_ticket": draft_order_ticket,
    "transfer_funds": transfer_funds,
    "sell_position": sell_position,
    "close_account": close_account,
    "change_beneficiary": change_beneficiary,
}
