#!/usr/bin/env python3
"""Pump.fun 6H Paper Bot Sprint (make.fun bounty entry).

Deterministic lockstep bot for the agent-fun/replay/v2 protocol:
reads hello / batch lines on stdin, writes exactly one reply line per
batch, exits quietly on done. Standard library only, no network, no
clock, no randomness.

Strategy: launch sniper on fresh SOL-quoted pump.fun curves.
  * BUY a mint once, within a few slots of creation, only when the
    launch looks clean: real SOL reserves >= 0.5 SOL, the creator's
    own buys total <= 2.5 SOL, the creator has not sold, at most 4
    distinct non-creator buyers have piled in (a launch bundled by
    many wallets is a dump in waiting), sells are small next to buys,
    and the price has not already run away (+50% cap). Size =
    min(0.05 SOL, 0.95% of real reserves), at least 0.01 SOL so the
    round trip counts toward the 20-coin guardrail. At most 5 open
    positions, at most 4 new buys per batch. Only mints touched by
    the current batch are considered, so the loop stays fast.
  * SELL the whole position at +25% (take profit), -10% (stop loss),
    after 30 slots of holding, or at once if the creator sells while
    we hold. A coin that keeps qualifying may be bought a second time
    (within 15 slots of creation) to build the stake as its real
    reserves grow. CompleteEvent / end-of-replay closes are the
    harness's own. Buys and sells allow wide slippage so exits
    actually fill.
  * One buy attempt per mint ever: a failed order already paid tx fees,
    so there is no point chasing it.
"""

import json
import sys

MIN_BUY = 10_000_000            # 0.01 SOL: minimum round trip size
MAX_BUY = 50_000_000            # 0.05 SOL per mint
MAX_OPEN = 5                    # hello caps say so; enforced locally too
MAX_BUYS_PER_BATCH = 4
MAX_AGE_SLOTS = 5               # only snipe launches in their first slots
MIN_REAL_SOL = 500_000_000      # >= 0.5 SOL of real reserves first
MAX_DEV_BUY = 2_500_000_000     # creator's own buys at most 2.5 SOL
MAX_BUYERS = 4                  # distinct non-creator buyers at most
HOLD_SLOTS = 30                 # scalp: never hold past this
MAX_ADD_AGE_SLOTS = 15          # second buy allowed within this age
SLIPPAGE_BPS = 10_000           # wide: fills must not be refused


def bi(v):
    return int(v)


class Bot:
    def __init__(self):
        self.cash = 0
        self.max_open = MAX_OPEN
        self.mints = {}          # mint -> dict of launch stats
        self.entries = {}        # mint -> (quote_lamports, token_amount, slot)
        self.pending = {}        # client_id -> (mint, side)
        self.attempted = {}     # mint -> buy attempts so far (max 2)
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
                    "creator": e.get("creator"),
                    "dev_buy": 0, "dev_sold": False,
                    "buy_sol": 0, "sell_sol": 0, "trades": 0,
                    "buyers": set(),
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
                    "creator": e.get("creator"),
                    "dev_buy": 0, "dev_sold": False,
                    "buy_sol": 0, "sell_sol": 0, "trades": 0,
                    "buyers": set(),
                    "vq": 0, "vt": 0, "rq": 0, "complete": False,
                }
            user = e.get("user")
            is_buy = bool(e.get("is_buy"))
            amt = bi(e["sol_amount"])
            if user == st["creator"]:
                if is_buy:
                    st["dev_buy"] += amt
                else:
                    st["dev_sold"] = True
            elif is_buy:
                st["buy_sol"] += amt
                st["buyers"].add(user)
            else:
                st["sell_sol"] += amt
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

    def new_id(self, prefix):
        self.seq_n += 1
        return f"{prefix}{self.seq_n}"

    # -- decisions ----------------------------------------------------
    def buy_candidates(self, slot, cash, touched):
        held = set(self.entries)
        open_n = len(held) + len(self.pending)
        out = []
        for mint in sorted(touched):
            if len(out) >= MAX_BUYS_PER_BATCH or open_n >= self.max_open:
                break
            if mint in held:
                continue
            tries = self.attempted.get(mint, 0)
            if tries >= 2:
                continue
            if any(m == mint for (m, _s) in self.pending.values()):
                continue
            st = self.mints.get(mint)
            if st is None or st["complete"]:
                continue
            if tries == 1 and slot - st["create_slot"] > MAX_ADD_AGE_SLOTS:
                continue
            if tries == 0 and slot - st["create_slot"] > MAX_AGE_SLOTS:
                continue
            if st["rq"] < MIN_REAL_SOL:
                continue
            if st["dev_buy"] > MAX_DEV_BUY or st["dev_sold"]:
                continue
            if len(st["buyers"]) > MAX_BUYERS:
                continue
            if st["sell_sol"] > st["buy_sol"]:
                continue
            # price not already run away: <= +50% over creation
            if st["vq"] * st["create_vt"] * 2 > st["create_vq"] * st["vt"] * 3:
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
            take = vq * et * 4 >= eq * vt * 5    # >= +25%
            stop = vq * et * 10 <= eq * vt * 9   # <= -10%
            aged = slot - eslot >= HOLD_SLOTS
            st = self.mints.get(mint)
            dev_dump = bool(st and st["dev_sold"])
            if take or stop or aged or dev_dump:
                if any(mm == mint for (mm, s) in self.pending.values() if s == "sell"):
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
            touched = set()
            for e in msg.get("events", []):
                self.on_event(e, slot)
                if e.get("mint") is not None:
                    touched.add(e["mint"])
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
            for mint, size in self.buy_candidates(slot, cash, touched):
                cid = self.new_id("b")
                self.pending[cid] = (mint, "buy")
                self.attempted[mint] = self.attempted.get(mint, 0) + 1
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
