from mt5_utils import get_todays_closed_trades, get_open_positions

class RiskManager:
    def __init__(self, daily_trade_limit=2):
        self.daily_trade_limit = daily_trade_limit

    def evaluate_trading_state(self):
        """
        Evaluates the current state based on the user's rules:
        - Max 2 trades per day.
        - Stop if last trade was a WIN or a LOSS.
        - Allowed to take 2nd trade ONLY if 1st trade was NO_TRIGGER (not taken or canceled).
          (If MT5 shows 1 closed deal with a profit/loss, that counts as a finished trade).
        """
        closed_deals = get_todays_closed_trades()
        open_positions = get_open_positions()

        # Count actual finished trades (where a position was closed)
        trades_taken_today = len(closed_deals)
        
        day_locked = False
        last_trade_result = None
        
        if trades_taken_today > 0:
            last_deal = closed_deals[-1]
            if last_deal.profit > 0:
                last_trade_result = "WIN"
                day_locked = True
            elif last_deal.profit < 0:
                last_trade_result = "LOSS"
                day_locked = True
            else:
                last_trade_result = "BREAKEVEN"
                # You might want to lock on breakeven too, but let's assume it counts as a finished trade.
                day_locked = True
        
        if len(open_positions) > 0:
            last_trade_result = "OPEN"
            # Don't take a new trade if one is currently open
            
        if trades_taken_today >= self.daily_trade_limit:
            day_locked = True
            
        return {
            "day_locked": day_locked,
            "trades_taken_today": trades_taken_today,
            "last_trade_result": last_trade_result,
            "open_positions": len(open_positions)
        }
