#!/usr/bin/env python3
"""Harbor Week Momentum: live US-equities paper bot for predicted.gg.

Built for the week-long make.fun race scored by annualized
MPPM(gamma=10): gamma 10 punishes variance hard, so the bot trades each
NYSE session intraday only and flattens before every close, keeping
overnight gap risk out of the score entirely. Each session it waits for
the first 30 minutes, blends SPY's intraday move with 5-day ETF momentum
to size total exposure (8%-45% of equity, never leveraged), spreads the
book over six liquid ETFs tilted toward the strongest names, and exits
on a -0.35% day stop, a trailing give-back, or 20 minutes before the
close. Six buys plus six sells per session clear the fills gate many
times over across the week. Every race order is tagged
mf1.<commit8>.<n> with a counter persisted before sending.

Paper money only: predicted.gg paper API, no real funds ever move.
predicted.gg serves no quotes, so prices come from Yahoo Finance's
public chart endpoint. The API key comes from env CT_API_KEY or a
secret file outside the repo and is never printed.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, time as dtime, timedelta, timezone

API = os.environ.get("PREDICTED_API_URL", "https://predicted.gg").rstrip("/")
RACE_END = datetime(2026, 12, 30, 22, 13, tzinfo=timezone.utc)  # 31 Dec 05:13 WIB
SYMBOLS = ("SPY", "QQQ", "IWM", "XLK", "XLF", "XLE")
ENTRY_AFTER = dtime(15, 0)     # 10:00 ET: first-half-hour momentum known
ENTRY_BEFORE = dtime(19, 30)   # 14:30 ET: too late to open a fresh book
EXIT_FROM = dtime(20, 40)      # 15:40 ET: flatten into the close
HALF_DAY_EXIT = dtime(17, 40)  # 12:40 ET on early-close days (24 Dec)
DAY_STOP = -0.0035
TRAIL_ARM = 0.0025
TRAIL_GIVEBACK = 0.0012
EARLY_CLOSE_DATES = {"2026-12-24"}


def log(message):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{stamp}] {message}", flush=True)


def exposure_for(score):
    """Total book exposure (equity fraction) from blended momentum."""
    if score >= 0.006:
        return 0.45
    if score >= 0.002:
        return 0.36
    if score >= -0.001:
        return 0.24
    if score >= -0.005:
        return 0.13
    return 0.08  # down tape: stay small, fills still count


def weights_for(scores):
    """Half equal-weight, half tilted to positive momentum, capped 28%."""
    positive = {s: max(scores.get(s, 0.0), 0.0) for s in SYMBOLS}
    total = sum(positive.values())
    weights = {}
    for symbol in SYMBOLS:
        tilt = positive[symbol] / total if total > 0 else 1.0 / len(SYMBOLS)
        weights[symbol] = 0.5 / len(SYMBOLS) + 0.5 * tilt
    for _ in range(len(SYMBOLS)):
        excess = sum(max(w - 0.28, 0.0) for w in weights.values())
        if excess <= 1e-12:
            break
        room = {s: max(0.28 - w, 0.0) for s, w in weights.items()}
        room_total = sum(room.values())
        weights = {s: min(w, 0.28) + excess * room[s] / room_total
                   for s, w in weights.items()}
    return weights


def blended_score(intraday, five_day):
    """0.6 intraday move + 0.4 scaled 5-day return, per symbol."""
    return {s: 0.6 * intraday.get(s, 0.0) + 0.4 * five_day.get(s, 0.0) / 5.0
            for s in SYMBOLS}


def http_json(url, key=None, payload=None):
    headers = {"Accept": "application/json",
               "User-Agent": "harbor-week-momentum/1.0"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = json.dumps(payload).encode() if payload is not None else None
    if data:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url, data=data, headers=headers,
        method="POST" if payload is not None else "GET")
    last = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                return json.loads(response.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            raise RuntimeError(f"HTTP {exc.code} {url}: {detail}") from None
        except Exception as exc:  # venue/feed drops connections; retry
            last = exc
            log(f"http retry {attempt + 1}/5 {url}: {exc}")
            time.sleep(2 + attempt * 2)
    raise RuntimeError(f"http failed {url}: {last}")


def yahoo_returns():
    """(intraday return since open, 5-day return) per symbol, Yahoo bars."""
    intraday, five_day = {}, {}
    for symbol in SYMBOLS:
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
               "?interval=5m&range=1d&includePrePost=false")
        doc = http_json(url)
        quote = doc["chart"]["result"][0]["indicators"]["quote"][0]
        opens = [v for v in quote["open"] if v]
        closes = [v for v in quote["close"] if v]
        if opens and closes:
            intraday[symbol] = closes[-1] / opens[0] - 1.0
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
               "?interval=1d&range=10d&includePrePost=false")
        doc = http_json(url)
        quote = doc["chart"]["result"][0]["indicators"]["quote"][0]
        daily = [v for v in quote["close"] if v]
        if len(daily) >= 6:
            five_day[symbol] = daily[-1] / daily[-6] - 1.0
    if "SPY" not in intraday:
        raise RuntimeError("no SPY bars from price feed")
    for symbol in SYMBOLS:
        intraday.setdefault(symbol, intraday["SPY"])
        five_day.setdefault(symbol, five_day.get("SPY", 0.0))
    return intraday, five_day


def load_key(secret_file):
    key = os.environ.get("CT_API_KEY", "")
    if key:
        return key
    if secret_file and os.path.exists(secret_file):
        stack = [json.load(open(secret_file))]
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                for name in ("api_key", "key", "token", "CT_API_KEY"):
                    if isinstance(cur.get(name), str) and cur[name]:
                        return cur[name]
                stack.extend(cur.values())
    return ""


class Bot:
    def __init__(self, args):
        self.args = args
        self.key = "" if args.dry_run else load_key(args.secret_file)
        if not args.dry_run and not self.key:
            raise SystemExit("no API key (env CT_API_KEY or --secret-file)")
        self.state = {"seq": 0, "fills": 0, "day": None, "entered": False,
                      "exited": False, "day_equity": None, "peak_equity": None}
        if os.path.exists(args.state):
            self.state.update(json.load(open(args.state)))

    def save(self):
        with open(self.args.state, "w") as fh:
            json.dump(self.state, fh, indent=2)

    def account_equity(self):
        if self.args.dry_run:
            return 100000.0
        return float(http_json(API + "/v1/account", self.key)["equity"])

    def positions(self):
        if self.args.dry_run:
            return [{"symbol": s, "qty": "1"} for s in SYMBOLS] \
                if self.state["entered"] and not self.state["exited"] else []
        doc = http_json(API + "/v1/positions", self.key)
        rows = doc.get("items") or doc.get("positions") or []
        return [p for p in rows if float(p.get("qty") or 0) != 0]

    def order(self, symbol, side, notional=None, qty=None):
        self.state["seq"] += 1
        tag = f"mf1.{self.args.commit8}.{self.state['seq']}"
        payload = {"client_order_id": tag, "symbol": symbol,
                   "asset_class": "stock", "side": side, "type": "market",
                   "time_in_force": "day"}
        if notional is not None:
            payload["notional"] = f"{notional:.2f}"
        else:
            payload["qty"] = f"{qty:.6f}"
        self.save()  # persist counter before sending: no tag reuse
        if self.args.dry_run:
            log(f"DRY {side} {symbol} {payload}")
            self.state["fills"] += 1
            self.save()
            return
        accepted = http_json(API + "/v1/orders", self.key, payload)
        order = accepted.get("order", accepted)
        if (float(order.get("filled_qty") or 0) > 0
                or order.get("status") in ("accepted", "filled")):
            self.state["fills"] += 1
        log(f"{tag} {side} {symbol} status={order.get('status')} "
            f"filled={order.get('filled_qty')} fills={self.state['fills']}")
        self.save()

    def enter(self):
        equity = self.account_equity()
        try:
            intraday, five_day = yahoo_returns()
            scores = blended_score(intraday, five_day)
            exposure = exposure_for(scores["SPY"])
        except Exception as exc:  # feed down: small equal-weight book
            log(f"price feed failed ({exc}); fallback exposure 0.18")
            scores = {s: 0.0 for s in SYMBOLS}
            exposure = 0.18
        weights = weights_for(scores)
        log(f"enter day={self.state['day']} equity={equity:.2f} "
            f"exposure={exposure:.2f} spy_score={scores['SPY']:+.4%} "
            "weights=" + ",".join(f"{s}:{weights[s]:.3f}" for s in SYMBOLS))
        for symbol in SYMBOLS:
            notional = equity * exposure * weights[symbol]
            if notional < 10.0:
                log(f"skip {symbol}: notional ${notional:.2f} below $10 floor")
                continue
            self.order(symbol, "buy", notional=notional)
        self.state.update(entered=True, exited=False, day_equity=equity,
                          peak_equity=equity)
        self.save()

    def exit_all(self, reason):
        held = self.positions()
        log(f"exit ({reason}): {len(held)} positions fills={self.state['fills']}")
        for position in held:
            qty = float(position["qty"])
            if qty > 0:
                self.order(position["symbol"], "sell", qty=qty)
        self.state["exited"] = True
        self.save()

    def tick(self, now):
        # ET is UTC-5 in December; session date in ET terms.
        et_now = now - timedelta(hours=5)
        day = et_now.strftime("%Y-%m-%d")
        clock = now.timetz().replace(tzinfo=None)
        if self.state["day"] != day:
            self.state.update(day=day, entered=False, exited=False,
                              day_equity=None, peak_equity=None)
            self.save()
            log(f"new session day {day} fills={self.state['fills']}")
        if now >= RACE_END:
            if not self.state["exited"]:
                self.exit_all("race end")
            return False
        exit_from = HALF_DAY_EXIT if day in EARLY_CLOSE_DATES else EXIT_FROM
        entry_before = dtime(16, 30) if day in EARLY_CLOSE_DATES else ENTRY_BEFORE
        if self.state["exited"]:
            return True
        if not self.state["entered"]:
            if ENTRY_AFTER <= clock <= entry_before:
                if not self.args.dry_run and self.positions():
                    log("positions already open; adopting book as entered")
                    equity = self.account_equity()
                    self.state.update(entered=True, day_equity=equity,
                                      peak_equity=equity)
                    self.save()
                else:
                    self.enter()
            return True
        equity = self.account_equity()
        base = self.state["day_equity"] or equity
        peak = max(self.state["peak_equity"] or equity, equity)
        self.state["peak_equity"] = peak
        self.save()
        gain = equity / base - 1.0
        log(f"hold day={day} equity={equity:.2f} gain={gain:+.4%} "
            f"peak_gain={peak / base - 1:+.4%} fills={self.state['fills']} "
            f"(gate >=10, tagged mf1.{self.args.commit8}.<n>)")
        if clock >= exit_from:
            self.exit_all("time exit before close")
        elif gain <= DAY_STOP:
            self.exit_all("day equity stop")
        elif (peak / base - 1.0 >= TRAIL_ARM
              and equity / peak - 1.0 <= -TRAIL_GIVEBACK):
            self.exit_all("trailing give-back")
        return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit8", required=True)
    ap.add_argument("--secret-file", default="")
    ap.add_argument("--state", default=".bot-state.json")
    ap.add_argument("--interval", type=int, default=180)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    assert len(args.commit8) == 8 and all(
        c in "0123456789abcdef" for c in args.commit8), "commit8 must be hex8"
    bot = Bot(args)
    log(f"start dry_run={args.dry_run} commit8={args.commit8} state={bot.state}")
    while True:
        try:
            keep_going = bot.tick(datetime.now(timezone.utc))
        except Exception as exc:  # keep the race bot alive through blips
            log(f"tick error: {exc}")
            keep_going = True
        if args.once or not keep_going:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
