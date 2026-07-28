from mt5_utils import get_todays_closed_trades, get_open_positions

class RiskManager:
    def __init__(self, daily_trade_limit=2, risk_usd=900.0, reward_usd=1800.0):
        self.daily_trade_limit = daily_trade_limit
        self.risk_usd = risk_usd
        self.reward_usd = reward_usd

    def evaluate_trading_state(self):
        """
        Evaluates the current state based on strict SMC rules:
        - Max 2 trades per day.
        - If 1st trade was a WIN -> Lock day (Stop trading).
        - If 1st trade was a LOSS -> Take 2nd trade.
        - If 2 trades closed today -> Lock day (Stop trading).
        - If an open position exists -> Do not open another position.
        """
        closed_deals = get_todays_closed_trades()
        open_positions = get_open_positions()

        trades_taken_today = len(closed_deals)
        day_locked = False
        last_trade_result = None

        if len(open_positions) > 0:
            return {
                "day_locked": True,
                "trades_taken_today": trades_taken_today,
                "last_trade_result": "OPEN_POSITION_ACTIVE",
                "open_positions": len(open_positions),
                "reason": "Trade currently active"
            }

        if trades_taken_today >= self.daily_trade_limit:
            day_locked = True
            reason = "Max 2 daily trades reached"
        elif trades_taken_today == 1:
            first_deal = closed_deals[0]
            if first_deal.profit > 0:
                day_locked = True
                last_trade_result = "WIN"
                reason = "First trade was a WIN (+1:2 achieved). Stopping for the day."
            else:
                last_trade_result = "LOSS"
                reason = "First trade was a LOSS. 1 trade remaining today."
        else:
            reason = "Ready for Trade #1"

        return {
            "day_locked": day_locked,
            "trades_taken_today": trades_taken_today,
            "last_trade_result": last_trade_result,
            "open_positions": 0,
            "reason": reason
        }
