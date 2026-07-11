import MetaTrader5 as mt5
import time

def manage_open_trades():
    """
    Scans all open positions matching our magic number.
    If price reaches 1:2 RR:
      - Close 50% volume.
      - Move Stop Loss to 1:1.
    (Take profit is already set to 1:3 at entry).
    """
    positions = mt5.positions_get(magic=123456)
    if positions is None or len(positions) == 0:
        return

    for pos in positions:
        symbol = pos.symbol
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            continue
            
        point = symbol_info.point
        tick = mt5.symbol_info_tick(symbol)
        
        # Calculate Risk and Levels
        if pos.type == mt5.ORDER_TYPE_BUY:
            risk = pos.price_open - pos.sl
            if risk <= 0: continue # Something is wrong, skip
            
            level_1_1 = pos.price_open + risk
            level_1_2 = pos.price_open + (2 * risk)
            
            # Check if we hit 1:2 AND we haven't moved our SL to profit yet
            if tick.bid >= level_1_2 and pos.sl < pos.price_open:
                print(f"[{symbol}] HIT 1:2 TARGET! Taking partials and moving SL...")
                
                # 1. Close 50% Volume
                half_vol = round(pos.volume / 2.0 / symbol_info.volume_step) * symbol_info.volume_step
                if half_vol >= symbol_info.volume_min:
                    close_req = {
                        "action": mt5.TRADE_ACTION_DEAL,
                        "symbol": pos.symbol,
                        "volume": half_vol,
                        "type": mt5.ORDER_TYPE_SELL,
                        "position": pos.ticket,
                        "price": tick.bid,
                        "deviation": 20,
                        "magic": 123456,
                        "comment": "Partial 1:2 Close",
                        "type_time": mt5.ORDER_TIME_GTC,
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    res_close = mt5.order_send(close_req)
                    if res_close.retcode != mt5.TRADE_RETCODE_DONE:
                        print(f"Failed to partial close: {res_close.retcode}")
                
                # 2. Modify SL to 1:1
                sl_req = {
                    "action": mt5.TRADE_ACTION_SLTP,
                    "symbol": pos.symbol,
                    "position": pos.ticket,
                    "sl": level_1_1,
                    "tp": pos.tp # Keep existing 1:3 TP
                }
                res_sl = mt5.order_send(sl_req)
                if res_sl.retcode != mt5.TRADE_RETCODE_DONE:
                    print(f"Failed to modify SL: {res_sl.retcode}")
                    
        elif pos.type == mt5.ORDER_TYPE_SELL:
            risk = pos.sl - pos.price_open
            if risk <= 0: continue
            
            level_1_1 = pos.price_open - risk
            level_1_2 = pos.price_open - (2 * risk)
            
            if tick.ask <= level_1_2 and pos.sl > pos.price_open:
                print(f"[{symbol}] HIT 1:2 TARGET! Taking partials and moving SL...")
                
                half_vol = round(pos.volume / 2.0 / symbol_info.volume_step) * symbol_info.volume_step
                if half_vol >= symbol_info.volume_min:
                    close_req = {
                        "action": mt5.TRADE_ACTION_DEAL,
                        "symbol": pos.symbol,
                        "volume": half_vol,
                        "type": mt5.ORDER_TYPE_BUY,
                        "position": pos.ticket,
                        "price": tick.ask,
                        "deviation": 20,
                        "magic": 123456,
                        "comment": "Partial 1:2 Close",
                        "type_time": mt5.ORDER_TIME_GTC,
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    res_close = mt5.order_send(close_req)
                    if res_close.retcode != mt5.TRADE_RETCODE_DONE:
                        print(f"Failed to partial close: {res_close.retcode}")
                
                sl_req = {
                    "action": mt5.TRADE_ACTION_SLTP,
                    "symbol": pos.symbol,
                    "position": pos.ticket,
                    "sl": level_1_1,
                    "tp": pos.tp 
                }
                res_sl = mt5.order_send(sl_req)
                if res_sl.retcode != mt5.TRADE_RETCODE_DONE:
                    print(f"Failed to modify SL: {res_sl.retcode}")
