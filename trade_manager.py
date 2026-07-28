import MetaTrader5 as mt5

MAGIC_NUMBER = 123456

def manage_open_trades():
    """
    Monitors all open positions:
    - When price reaches +1R ($900 unrealized profit), move Stop Loss to Breakeven (entry_price).
    - Never touch Take Profit (leaves it strictly at 1:2 R:R = $1,800).
    - Never interfere otherwise.
    """
    positions = mt5.positions_get(magic=MAGIC_NUMBER)
    if positions is None or len(positions) == 0:
        return

    for pos in positions:
        symbol = pos.symbol
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            continue
            
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            continue

        entry_price = pos.price_open
        sl_price = pos.sl
        
        if sl_price == 0:
            continue  # Safety check

        # BUY POSITION
        if pos.type == mt5.ORDER_TYPE_BUY:
            initial_risk = entry_price - sl_price
            if initial_risk <= 0:
                continue

            target_1r = entry_price + initial_risk  # +1R level

            # If current price reached +1R AND Stop Loss is still below entry price
            if tick.bid >= target_1r and sl_price < entry_price:
                print(f"[{symbol}] +1R Target Reached! Moving Stop Loss to Breakeven ({entry_price})...")
                sl_req = {
                    "action": mt5.TRADE_ACTION_SLTP,
                    "symbol": symbol,
                    "position": pos.ticket,
                    "sl": float(entry_price),  # Breakeven
                    "tp": float(pos.tp)         # Retain strict 1:2 TP
                }
                res = mt5.order_send(sl_req)
                if res.retcode == mt5.TRADE_RETCODE_DONE:
                    print(f"[{symbol}] Stop Loss moved to Breakeven successfully!")
                else:
                    print(f"[{symbol}] Failed to move SL to Breakeven: {res.retcode}")

        # SELL POSITION
        elif pos.type == mt5.ORDER_TYPE_SELL:
            initial_risk = sl_price - entry_price
            if initial_risk <= 0:
                continue

            target_1r = entry_price - initial_risk  # +1R level

            # If current price reached +1R AND Stop Loss is still above entry price
            if tick.ask <= target_1r and sl_price > entry_price:
                print(f"[{symbol}] +1R Target Reached! Moving Stop Loss to Breakeven ({entry_price})...")
                sl_req = {
                    "action": mt5.TRADE_ACTION_SLTP,
                    "symbol": symbol,
                    "position": pos.ticket,
                    "sl": float(entry_price),  # Breakeven
                    "tp": float(pos.tp)         # Retain strict 1:2 TP
                }
                res = mt5.order_send(sl_req)
                if res.retcode == mt5.TRADE_RETCODE_DONE:
                    print(f"[{symbol}] Stop Loss moved to Breakeven successfully!")
                else:
                    print(f"[{symbol}] Failed to move SL to Breakeven: {res.retcode}")
