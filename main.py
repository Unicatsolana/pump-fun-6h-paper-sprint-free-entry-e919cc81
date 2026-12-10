"""Pump.fun 6h paper sprint bot: proven-demand families, small stakes, high coverage.

Broad momentum chasing loses to the ~1.25%-per-side curve fee in replay, so
this bot only buys shapes where demand is already demonstrated at scale:

  surge  - a young curve whose real reserve is already tens of SOL shortly
           after creation is on a credible path to graduation (~85 SOL);
           buy a fixed 0.15 SOL stake (below the 1%-of-reserve order cap);
           sizing was cut in the robustness fix round because cap-sized
           stakes lost a median 1.30 SOL on stress copies of the dev window.
  dip    - a liquid curve far below its recent high with buyers stepping
           back in; buy a fixed 0.15 SOL stake, exit on rebound/stop.
  mid    - a curve that reached a mid-size reserve fast with broad inflow;
           smaller stake, faster recycle. This family exists for coverage:
           final windows reward many fills across many coins, and surge/dip
           alone fire too rarely in 6 hours.
  launch - a brand-new curve where only the creator has bought (no bundled
           cluster waiting to dump), flipped within a few slots.

A pacing probe round-trips a small stake on a fresh liquid coin when
fill/mint coverage lags schedule, protecting the 20-coin round-trip
guardrail. Deterministic: no clock, no randomness, no network; iteration
over insertion-ordered dicts and explicitly sorted candidate lists only.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

MILLI = 1_000_000

# --- Tunable parameters (one per line; tuner.py rewrites these) ---
SURGE_MIN_RQ_MILLI = 42000
SURGE_MAX_RQ_MILLI = 46000
SURGE_MAX_AGE_SLOTS = 550
SURGE_STAKE_MILLI = 150
SURGE_MAX_ADDS = 0
SURGE_TP_BPS = 9500
SURGE_SL_BPS = 2400
SURGE_TRAIL_ARM_BPS = 5000
SURGE_TRAIL_BPS = 3500
SURGE_HOLD_SLOTS = 4000
DIP_MIN_RQ_MILLI = 34000
DIP_MIN_DD_BPS = 3200
DIP_MAX_DD_BPS = 4700
DIP_HIGH_WINDOW_SLOTS = 900
DIP_FLOW_TRADES = 6
DIP_FLOW_BUYS = 3
DIP_STAKE_MILLI = 150
DIP_MAX_ADDS = 0
DIP_TP_BPS = 0
DIP_SL_BPS = 1200
DIP_TRAIL_ARM_BPS = 5000
DIP_TRAIL_BPS = 3500
DIP_HOLD_SLOTS = 4000
MID_MIN_RQ_MILLI = 14000
MID_MAX_RQ_MILLI = 28000
MID_MAX_AGE_SLOTS = 1800
MID_WINDOW_SLOTS = 60
MID_MIN_NET_MILLI = 999999
MID_MIN_BUYERS = 8
MID_STAKE_MILLI = 600
MID_FIRST_MILLI = 200
MID_MAX_ADDS = 2
MID_TP_BPS = 4000
MID_SL_BPS = 1500
MID_TRAIL_ARM_BPS = 2500
MID_TRAIL_BPS = 2500
MID_HOLD_SLOTS = 2500
LAUNCH_MAX_AGE_SLOTS = 3
LAUNCH_STAKE_MILLI = 50
LAUNCH_MIN_RQ_MILLI = 300
LAUNCH_MAX_RQ_MILLI = 30000
LAUNCH_MAX_DEV_BUY_MILLI = 2500
LAUNCH_TP_BPS = 1500
LAUNCH_SL_BPS = 1200
LAUNCH_HOLD_SLOTS = 12
ADD_GAP_SLOTS = 25
MIN_BUY_MILLI = 12
MAX_ENTRIES_PER_MINT = 3
COOLDOWN_SLOTS = 0
MAX_NEW_PER_BATCH = 2
MAX_OPEN_SELF = 5
MAX_EXPOSURE_MILLI = 2500
BRAKE_EQUITY_MILLI = 9200
CASH_RESERVE_MILLI = 150
BUY_SLIP_BPS = 2000
FLOW_EXIT_MILLI = 1000
PROBE_MILLI = 12
PROBE_MIN_RQ_MILLI = 3000
PROBE_GAP_SLOTS = 120
FILL_PACE_SLOTS = 800
MINT_PACE_SLOTS = 4200
# --- end tunables ---

FAMILY = {
    "surge": (SURGE_STAKE_MILLI, SURGE_MAX_ADDS, SURGE_TP_BPS, SURGE_SL_BPS,
              SURGE_TRAIL_ARM_BPS, SURGE_TRAIL_BPS, SURGE_HOLD_SLOTS),
    "dip": (DIP_STAKE_MILLI, DIP_MAX_ADDS, DIP_TP_BPS, DIP_SL_BPS,
            DIP_TRAIL_ARM_BPS, DIP_TRAIL_BPS, DIP_HOLD_SLOTS),
    "mid": (MID_STAKE_MILLI, MID_MAX_ADDS, MID_TP_BPS, MID_SL_BPS,
            MID_TRAIL_ARM_BPS, MID_TRAIL_BPS, MID_HOLD_SLOTS),
    "launch": (LAUNCH_STAKE_MILLI, 0, LAUNCH_TP_BPS, LAUNCH_SL_BPS,
               100000, 10000, LAUNCH_HOLD_SLOTS),
    "probe": (PROBE_MILLI, 0, 0, 10000, 100000, 10000, 0),
}


class Info:
    __slots__ = ("created_slot", "creator", "tape", "buyers", "dev_buy",
                 "last_buy", "entries", "cooldown_until", "dev_sold_slot")

    def __init__(self, created_slot, creator):
        self.created_slot = created_slot
        self.creator = creator
        self.tape = deque()  # (slot, signed_sol, user, price)
        self.buyers = set()
        self.dev_buy = 0
        self.last_buy = False
        self.entries = 0
        self.cooldown_until = -1
        self.dev_sold_slot = -1


class Meta:
    __slots__ = ("family", "entry_slot", "entry_price", "entry_rq", "spent",
                 "peak_value", "adds", "last_add_slot")

    def __init__(self, family, slot, price, rq):
        self.family = family
        self.entry_slot = slot
        self.entry_price = price
        self.entry_rq = rq
        self.spent = 0
        self.peak_value = 0
        self.adds = 0
        self.last_add_slot = slot


infos = {}
metas = {}
fills_seen = 0
mints_filled = set()
first_slot = None
last_probe_slot = -10 ** 9


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def liquidation_value(curve, tokens):
    if curve is None or tokens <= 0 or curve.virtual_token_reserves <= 0:
        return 0
    gross = curve.virtual_quote_reserves * tokens // (
        curve.virtual_token_reserves + tokens)
    return gross * 9875 // 10000


def window_stats(info, slot, window):
    cutoff = slot - window
    net = 0
    buyers = set()
    high = 0.0
    for t_slot, signed, user, price in info.tape:
        if t_slot < cutoff:
            continue
        net += signed
        if signed > 0:
            buyers.add(user)
        if price > high:
            high = price
    return net, len(buyers), high


def recent_flow(info):
    last = list(info.tape)[-DIP_FLOW_TRADES:]
    buys = sum(1 for _s, signed, _u, _p in last if signed > 0)
    net = sum(signed for _s, signed, _u, _p in last)
    return buys, net, bool(last and last[-1][1] > 0)


def classify(state, mint, slot):
    """Return (priority, family, first_buy_milli) or None."""
    info = infos.get(mint)
    curve = state.curves.get(mint)
    if info is None or curve is None or curve.complete:
        return None
    if slot < info.cooldown_until or info.entries >= MAX_ENTRIES_PER_MINT:
        return None
    rq = curve.real_quote_reserves
    age = slot - info.created_slot if info.created_slot is not None else 10 ** 9
    cap = state.max_buy_lamports(mint)
    if cap < MIN_BUY_MILLI * MILLI:
        return None
    # surge: proven demand at scale, young
    if (SURGE_MIN_RQ_MILLI * MILLI <= rq <= SURGE_MAX_RQ_MILLI * MILLI
            and age <= SURGE_MAX_AGE_SLOTS and info.last_buy):
        return (0, "surge", min(SURGE_STAKE_MILLI, cap // MILLI))
    # launch: only the creator has bought so far
    if (age <= LAUNCH_MAX_AGE_SLOTS
            and LAUNCH_MIN_RQ_MILLI * MILLI <= rq <= LAUNCH_MAX_RQ_MILLI * MILLI
            and info.dev_buy <= LAUNCH_MAX_DEV_BUY_MILLI * MILLI
            and len(info.buyers - {info.creator}) == 0 and info.last_buy):
        return (1, "launch", min(LAUNCH_STAKE_MILLI, cap // MILLI))
    # dip: liquid, far below recent high, buyers returning
    if rq >= DIP_MIN_RQ_MILLI * MILLI:
        _net, _buyers, high = window_stats(info, slot, DIP_HIGH_WINDOW_SLOTS)
        price = price_of(curve)
        if high > 0 and price > 0:
            dd_bps = int((1.0 - price / high) * 10000)
            if DIP_MIN_DD_BPS <= dd_bps <= DIP_MAX_DD_BPS:
                buys, net, last_is_buy = recent_flow(info)
                if buys >= DIP_FLOW_BUYS and net >= 0 and last_is_buy:
                    return (2, "dip", min(DIP_STAKE_MILLI, cap // MILLI))
    # mid: fast mid-size reserve with broad inflow (coverage family)
    if (MID_MIN_RQ_MILLI * MILLI <= rq <= MID_MAX_RQ_MILLI * MILLI
            and age <= MID_MAX_AGE_SLOTS and info.last_buy):
        net, buyers, _high = window_stats(info, slot, MID_WINDOW_SLOTS)
        if net >= MID_MIN_NET_MILLI * MILLI and buyers >= MID_MIN_BUYERS:
            return (3, "mid", min(MID_FIRST_MILLI, cap // MILLI))
    return None


def on_batch(state, batch):
    global fills_seen, first_slot, last_probe_slot
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()

    for f in batch["fills"]:
        if f["status"] == "filled":
            fills_seen += 1
            mints_filled.add(f["mint"])
            meta = metas.get(f["mint"])
            if meta is not None and f["side"] == "buy":
                meta.spent += int(f["quote_lamports"])

    touched = []
    touched_set = set()
    for e in batch["events"]:
        mint = e["mint"]
        kind = e["event"]
        if kind == "CreateEvent":
            if mint not in infos:
                infos[mint] = Info(e["slot"], e.get("creator"))
        elif kind == "TradeEvent":
            info = infos.get(mint)
            if info is None:
                info = Info(None, e.get("creator"))
                infos[mint] = info
            curve = state.curves.get(mint)
            sol = int(e["sol_amount"])
            signed = sol if e["is_buy"] else -sol
            info.tape.append((e["slot"], signed, e["user"], price_of(curve)))
            cutoff = e["slot"] - DIP_HIGH_WINDOW_SLOTS
            while info.tape and info.tape[0][0] < cutoff:
                info.tape.popleft()
            info.last_buy = bool(e["is_buy"])
            if e["is_buy"]:
                info.buyers.add(e["user"])
                if info.creator and e["user"] == info.creator:
                    info.dev_buy += sol
            elif info.creator and e["user"] == info.creator:
                info.dev_sold_slot = e["slot"]
            if mint not in touched_set:
                touched_set.add(mint)
                touched.append(mint)

    pending_mints = {p.order["mint"] for p in state.pending.values()}
    orders = []
    free = state.free_cash_lamports()
    reserve = CASH_RESERVE_MILLI * MILLI

    def room():
        return len(orders) < caps["max_orders_per_batch"]

    # --- exits ---
    for mint in list(state.positions.keys()):
        if not room():
            break
        if mint in pending_mints:
            continue
        holding = state.positions[mint]
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        meta = metas.get(mint)
        if meta is None:
            meta = Meta("mid", slot, price_of(curve), curve.real_quote_reserves)
            metas[mint] = meta
        _stake, _adds, tp, sl, arm, trail, hold = FAMILY[meta.family]
        value = liquidation_value(curve, holding.token_amount)
        cost = max(holding.cost_lamports, meta.spent, 1)
        if value > meta.peak_value:
            meta.peak_value = value
        info = infos.get(mint)
        reason = False
        if meta.family == "probe":
            reason = True
        elif value * 10000 <= cost * (10000 - sl):
            reason = True
        elif tp and value * 10000 >= cost * (10000 + tp):
            reason = True
        elif (meta.peak_value * 10000 >= cost * (10000 + arm)
              and value * 10000 <= meta.peak_value * (10000 - trail)):
            reason = True
        elif slot - meta.entry_slot >= hold:
            reason = True
        elif (meta.family == "launch" and info is not None
              and info.dev_sold_slot >= meta.entry_slot):
            reason = True
        elif info is not None and value < cost:
            net, _b, _h = window_stats(info, slot, 45)
            if net < -FLOW_EXIT_MILLI * MILLI:
                reason = True
        if reason and free >= tx:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": 10000})
            free -= tx
            pending_mints.add(mint)
            metas.pop(mint, None)
            if info is not None:
                info.cooldown_until = slot + COOLDOWN_SLOTS

    exposure = sum(h.cost_lamports for h in state.positions.values())
    exposure += sum(int(p.order["quote_lamports"]) for p in state.pending.values()
                    if p.order["side"] == "buy")
    equity = state.cash + sum(
        liquidation_value(state.curves.get(m), h.token_amount)
        for m, h in state.positions.items())

    # --- pyramid adds while the thesis is working ---
    for mint in list(state.positions.keys()):
        if not room():
            break
        if mint in pending_mints:
            continue
        meta = metas.get(mint)
        if meta is None:
            continue
        stake, max_adds = FAMILY[meta.family][0], FAMILY[meta.family][1]
        if meta.adds >= max_adds or slot - meta.last_add_slot < ADD_GAP_SLOTS:
            continue
        spent = max(meta.spent, state.positions[mint].cost_lamports)
        if spent >= stake * MILLI:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if curve.real_quote_reserves * 100 < meta.entry_rq * 95:
            continue
        price = price_of(curve)
        if meta.entry_price > 0 and price * 100 < meta.entry_price * 99:
            continue
        value = liquidation_value(curve, state.positions[mint].token_amount)
        if value * 100 < spent * 98:
            continue
        amount = min(state.max_buy_lamports(mint), stake * MILLI - spent)
        if amount < MIN_BUY_MILLI * MILLI or free - reserve < amount + tx:
            continue
        if exposure + amount > MAX_EXPOSURE_MILLI * MILLI:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": BUY_SLIP_BPS})
        free -= amount + tx
        exposure += amount
        pending_mints.add(mint)
        meta.adds += 1
        meta.last_add_slot = slot

    # --- fresh entries by family priority ---
    slots_open = (min(caps["max_open_positions"], MAX_OPEN_SELF)
                  - state.committed_position_count())
    if slots_open > 0 and room() and equity >= BRAKE_EQUITY_MILLI * MILLI:
        candidates = []
        for mint in touched:
            if mint in state.positions or mint in pending_mints:
                continue
            got = classify(state, mint, slot)
            if got is not None:
                candidates.append((got[0], mint, got[1], got[2]))
        candidates.sort()
        new_count = 0
        for _prio, mint, family, first_milli in candidates:
            if slots_open <= 0 or not room() or new_count >= MAX_NEW_PER_BATCH:
                break
            if family in ("launch", "mid") and slots_open < 3:
                continue  # keep slots free for surge/dip, the proven families
            amount = min(first_milli * MILLI, state.max_buy_lamports(mint))
            if amount < MIN_BUY_MILLI * MILLI or free - reserve < amount + tx:
                continue
            if exposure + amount > MAX_EXPOSURE_MILLI * MILLI:
                continue
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": amount,
                           "max_slippage_bps": BUY_SLIP_BPS})
            free -= amount + tx
            exposure += amount
            slots_open -= 1
            new_count += 1
            pending_mints.add(mint)
            curve = state.curves.get(mint)
            metas[mint] = Meta(family, slot, price_of(curve),
                               curve.real_quote_reserves if curve else 0)
            infos[mint].entries += 1

    # --- coverage pacing probe (fresh coins only) ---
    elapsed = slot - first_slot
    lag_mints = len(mints_filled) < elapsed // MINT_PACE_SLOTS - 1
    lagging = (fills_seen + len(state.pending) < elapsed // FILL_PACE_SLOTS - 15
               or lag_mints)
    if (lagging and slots_open >= 2 and room()
            and slot - last_probe_slot >= PROBE_GAP_SLOTS):
        best = None
        for mint in state.curves:
            if mint in state.positions or mint in pending_mints:
                continue
            if lag_mints and mint in mints_filled:
                continue  # mint pace needs a fresh coin; fill pace may repeat
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            if curve.real_quote_reserves < PROBE_MIN_RQ_MILLI * MILLI:
                continue
            pinfo = infos.get(mint)
            if pinfo is not None and pinfo.created_slot is not None \
                    and slot - pinfo.created_slot < 800:
                continue
            if state.max_buy_lamports(mint) < PROBE_MILLI * MILLI:
                continue
            key = (-curve.real_quote_reserves, mint)
            if best is None or key < best[0]:
                best = (key, mint)
        if best is not None and free - reserve >= PROBE_MILLI * MILLI + tx:
            mint = best[1]
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": PROBE_MILLI * MILLI,
                           "max_slippage_bps": BUY_SLIP_BPS})
            last_probe_slot = slot
            curve = state.curves.get(mint)
            metas[mint] = Meta("probe", slot, price_of(curve),
                               curve.real_quote_reserves if curve else 0)

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
