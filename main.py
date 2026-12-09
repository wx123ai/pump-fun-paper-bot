#!/usr/bin/env python3
"""Pump.fun 6H Paper Bot Sprint (make.fun bounty entry).

Deterministic lockstep bot for the agent-fun/replay/v2 protocol:
reads hello / batch lines on stdin, writes exactly one reply line per
batch, exits quietly on done. Standard library only, no network, no
clock, no randomness.

Strategy: early-momentum sniper on fresh SOL-quoted pump.fun curves.
  * BUY a mint once, soon after creation, only when real buy flow is
    strong (buy SOL >= 1.5x sell SOL, >= 1 SOL of buys), the price is
    already up >= 5% from creation, and real SOL reserves are deep
    enough that a >= 0.01 SOL buy fits under the 1%-of-reserves cap.
    Size = min(0.05 SOL, 0.95% of real reserves). At most 5 open
    positions, at most 4 new buys per batch.
  * SELL the whole position at +100% (take profit), -12% (stop loss),
    or after 2400 slots (~16 min) of holding, whichever comes first.
    CompleteEvent / end-of-replay closes are the harness's own.
    Rationale: pump.fun winners are fat-tailed — a few coins run
    2-10x while most fade — so the exit is wide on the upside and
    tight on the downside, and entry demands stronger early flow
    (buys >= 2x sells, >= 2 SOL of buys, price already +10%).
  * One buy attempt per mint ever: a failed order already paid tx fees,
    so there is no point chasing it.
"""

import json
import sys

LAMPORT = 1_000_000_000
MIN_BUY = 10_000_000            # 0.01 SOL: minimum round trip size
MAX_BUY = 50_000_000            # 0.05 SOL per mint
MAX_OPEN = 5                    # hello caps say so; enforced locally too
MAX_BUYS_PER_BATCH = 4
MAX_AGE_SLOTS = 300             # only snipe freshly created mints
MIN_BUY_SOL = 2_000_000_000     # >= 2 SOL of recorded buys first
HOLD_SLOTS = 2400               # time exit
SLIPPAGE_BPS = 500


def bi(v):
    return int(v)


class Bot:
    def __init__(self):
        self.cash = 0
        self.max_open = MAX_OPEN
        self.mints = {}          # mint -> dict of flow stats
        self.entries = {}        # mint -> (quote_lamports, token_amount, slot)
        self.pending = {}        # client_id -> mint (buy awaiting resolution)
        self.attempted = set()   # mints we already tried to buy once
        self.seq_n = 0

    # -- event intake -------------------------------------------------
    def on_event(self, e, slot):
        mint = e.get("mint")
        if mint is None:
            return
        kind = e.get("event")
        if kind == "CreateEvent":
            if mint not in self.mints:
                self.mints[mint] = {
                    "create_slot": slot,
                    "create_vq": bi(e["virtual_quote_reserves"]),
                    "create_vt": bi(e["virtual_token_reserves"]),
                    "buy_sol": 0, "sell_sol": 0, "trades": 0,
                    "vq": bi(e["virtual_quote_reserves"]),
                    "vt": bi(e["virtual_token_reserves"]),
                    "rq": 0, "complete": False,
                }
        elif kind == "TradeEvent":
            st = self.mints.get(mint)
            if st is None:
                st = self.mints[mint] = {
                    "create_slot": slot,
                    "create_vq": bi(e["virtual_quote_reserves"]),
                    "create_vt": bi(e["virtual_token_reserves"]),
                    "buy_sol": 0, "sell_sol": 0, "trades": 0,
                    "vq": 0, "vt": 0, "rq": 0, "complete": False,
                }
            if e.get("is_buy"):
                st["buy_sol"] += bi(e["sol_amount"])
            else:
                st["sell_sol"] += bi(e["sol_amount"])
            st["trades"] += 1
            st["vq"] = bi(e["virtual_quote_reserves"])
            st["vt"] = bi(e["virtual_token_reserves"])
            st["rq"] = bi(e["real_quote_reserves"])
        elif kind == "CompleteEvent":
            st = self.mints.get(mint)
            if st is not None:
                st["complete"] = True

    # -- fills --------------------------------------------------------
    def on_fill(self, f):
        cid = f.get("client_id", "")
        pend = self.pending.pop(cid, None)
        if pend is None:
            return
        mint, side = pend
        if side == "buy" and f.get("status") == "filled":
            self.entries[mint] = (
                bi(f["quote_lamports"]),
                bi(f["token_amount"]),
                bi(f["slot"]),
            )

    # -- decisions ----------------------------------------------------
    def buy_candidates(self, slot, cash):
        held = set(self.entries)
        open_n = len(held) + len(self.pending)
        out = []
        for mint in sorted(self.mints):
            if len(out) >= MAX_BUYS_PER_BATCH or open_n >= self.max_open:
                break
            if mint in held or mint in self.attempted:
                continue
            if any(m == mint for (m, _s) in self.pending.values()):
                continue
            st = self.mints[mint]
            if st["complete"]:
                continue
            if slot - st["create_slot"] > MAX_AGE_SLOTS:
                continue
            if st["trades"] < 8 or st["buy_sol"] < MIN_BUY_SOL:
                continue
            if st["buy_sol"] < st["sell_sol"] * 2:  # buys < 2x sells
                continue
            # price up >= 10% from creation (integer cross-multiplication)
            if st["vq"] * st["create_vt"] * 10 < st["create_vq"] * st["vt"] * 11:
                continue
            size = min(MAX_BUY, st["rq"] * 95 // 10000)
            if size < MIN_BUY:
                continue
            if size > cash:
                continue
            out.append((mint, size))
            open_n += 1
            cash -= size
        return out

    def sell_orders(self, slot, marks, positions):
        mark = {m["mint"]: m for m in marks}
        orders = []
        for pos in positions:
            mint = pos["mint"]
            entry = self.entries.get(mint)
            if entry is None:
                continue
            m = mark.get(mint)
            if m is None:
                continue
            eq, et, eslot = entry
            vq, vt = bi(m["virtual_quote_reserves"]), bi(m["virtual_token_reserves"])
            if vt <= 0 or et <= 0:
                continue
            # current price vs entry price: vq/vt vs eq/et
            take = vq * et >= eq * vt * 2        # >= +100%
            stop = vq * et * 25 <= eq * vt * 22   # <= -12%
            aged = slot - eslot >= HOLD_SLOTS
            if take or stop or aged:
                if any(m == mint for _, (m, s) in self.pending.items() if s == "sell"):
                    continue
                tokens = bi(pos["token_amount"])
                if tokens > 0:
                    cid = self.new_id("s")
                    self.pending[cid] = (mint, "sell")
                    orders.append({
                        "side": "sell",
                        "client_id": cid,
                        "mint": mint,
                        "token_amount": str(tokens),
                        "max_slippage_bps": SLIPPAGE_BPS,
                    })
        return orders

    def new_id(self, prefix):
        self.seq_n += 1
        return f"{prefix}{self.seq_n}"

    # -- main loop ----------------------------------------------------
    def run(self):
        out = sys.stdout
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            msg = json.loads(line)
            mtype = msg.get("type")
            if mtype == "hello":
                self.cash = bi(msg["capital"]["lamports"])
                self.max_open = int(msg["caps"]["max_open_positions"])
                continue
            if mtype == "done":
                break
            if mtype != "batch":
                continue
            slot = int(msg["slot"])
            for e in msg.get("events", []):
                self.on_event(e, slot)
            for f in msg.get("fills", []):
                self.on_fill(f)
            account = msg.get("account", {})
            self.cash = bi(account.get("cash_lamports", self.cash))
            positions = account.get("positions", [])
            # drop entries whose position is gone (sold / closed by harness)
            live = {p["mint"] for p in positions}
            for mint in list(self.entries):
                if mint not in live:
                    del self.entries[mint]
            orders = self.sell_orders(slot, msg.get("marks", []), positions)
            cash = self.cash
            for mint, size in self.buy_candidates(slot, cash):
                cid = self.new_id("b")
                self.pending[cid] = (mint, "buy")
                self.attempted.add(mint)
                orders.append({
                    "side": "buy",
                    "client_id": cid,
                    "mint": mint,
                    "quote_lamports": str(size),
                    "max_slippage_bps": SLIPPAGE_BPS,
                })
                cash -= size
                if len(orders) >= 16:
                    break
            reply = {"type": "reply", "seq": msg["seq"], "orders": orders}
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()


def main():
    Bot().run()


if __name__ == "__main__":
    main()
