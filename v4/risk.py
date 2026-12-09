"""Paper-only risk gate. No wallet or order submission."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Snapshot:
    mint_revoked: bool
    freeze_revoked: bool
    sell_simulated: bool
    liquidity_verified: bool
    sniper_share: float
    smart_wallets: int
    volume_ratio: float
    slippage: float
    age_seconds: float

def evaluate(s: Snapshot, equity: float, daily_loss: float, open_exposure: float):
    values = (s.sniper_share, s.volume_ratio, s.slippage, s.age_seconds,
              equity, daily_loss, open_exposure, s.smart_wallets)
    if not all(math.isfinite(x) and x >= 0 for x in values):
        return False, 0.0, "invalid data"
    if equity <= 0 or daily_loss >= equity * .03:
        return False, 0.0, "daily loss limit"
    if not all(x is True for x in (s.mint_revoked, s.freeze_revoked,
                                    s.sell_simulated, s.liquidity_verified)):
        return False, 0.0, "security checks"
    if s.age_seconds > 2 or s.sniper_share >= .20 or s.smart_wallets < 3:
        return False, 0.0, "stale data or concentration"
    if s.volume_ratio < 3 or s.slippage > .02:
        return False, 0.0, "momentum or slippage"
    size = min(10.0, equity * .01, max(0.0, equity * .05 - open_exposure))
    return size > 0, size, "paper only" if size > 0 else "exposure limit"
