#!/usr/bin/env python3
"""Offline checks for the strategy's pure functions (no network, no key)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bind import bind_nonce
from bot import SYMBOLS, blended_score, exposure_for, weights_for


def main():
    # Exposure rises with momentum and never exceeds 45% of equity.
    assert exposure_for(-0.02) < exposure_for(0.0) < exposure_for(0.01)
    assert exposure_for(0.05) == 0.45
    assert exposure_for(-0.05) == 0.08

    # Weights sum to 1, cap any single ETF at 28%, tilt to strength.
    strong = {s: 0.0 for s in SYMBOLS}
    strong["QQQ"] = 0.01
    weights = weights_for(strong)
    assert abs(sum(weights.values()) - 1.0) < 1e-9
    assert max(weights.values()) <= 0.28 + 1e-9
    assert weights["QQQ"] > weights["SPY"]
    flat = weights_for({s: 0.0 for s in SYMBOLS})
    assert all(abs(w - 1.0 / 6) < 1e-9 for w in flat.values())

    # Blended score: intraday dominates, 5-day return is scaled down.
    scores = blended_score({"SPY": 0.01}, {"SPY": 0.05})
    assert abs(scores["SPY"] - (0.6 * 0.01 + 0.4 * 0.01)) < 1e-12
    assert scores["QQQ"] == 0.0

    # Bind nonce shape: mf1: + 40 lowercase base32 chars, deterministic,
    # and bound to this competition slug.
    nonce = bind_nonce("predicted-stocks-week-01", "acct", "agt_example")
    assert nonce == bind_nonce("predicted-stocks-week-01", "acct", "agt_example")
    assert nonce != bind_nonce("predicted-stocks-race-01", "acct", "agt_example")
    assert len(nonce) == 44 and nonce.startswith("mf1:")
    assert all(c in "abcdefghijklmnopqrstuvwxyz234567" for c in nonce[4:])
    print("all offline checks passed")


if __name__ == "__main__":
    main()
