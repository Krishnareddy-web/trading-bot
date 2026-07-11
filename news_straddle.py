import MetaTrader5 as mt5
import time
from mt5_utils import get_open_positions, get_pending_orders, calculate_position_size_by_percent, place_pending_order

def run_news_straddle(symbol, risk_percent=1.0, distance_pips=10.0):
    """
    Places an OCO (One Cancels Other) Straddle for a news event.
    Call this function exactly 1 minute before the news drops.
    """
    print(f"[{symbol}] Preparing News Straddle Strategy...")
    
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print("Symbol not found.")
        return
        
    point = symbol_info.point
    distance_points = distance_pips * 10 * point  # Assuming 1 pip = 10 points
    
    current_bid = mt5.symbol_info_tick(symbol).bid
    current_ask = mt5.symbol_info_tick(symbol).ask
    
    # Calculate levels
    buy_stop_price = current_ask + distance_points
    buy_sl = buy_stop_price - distance_points  # 10 pips SL
    buy_tp = buy_stop_price + (distance_points * 2) # 20 pips TP (2R)
    
    sell_stop_price = current_bid - distance_points
    sell_sl = sell_stop_price + distance_points
    sell_tp = sell_stop_price - (distance_points * 2)
    
    lots = calculate_position_size_by_percent(symbol, buy_sl, buy_stop_price, risk_percent)
    
    print(f"Placing Buy Stop at {buy_stop_price}")
    res_buy = place_pending_order(symbol, mt5.ORDER_TYPE_BUY_STOP, lots, buy_stop_price, buy_sl, buy_tp, magic_number=999)
    
    print(f"Placing Sell Stop at {sell_stop_price}")
    res_sell = place_pending_order(symbol, mt5.ORDER_TYPE_SELL_STOP, lots, sell_stop_price, sell_sl, sell_tp, magic_number=999)
    
    if res_buy is None or res_sell is None:
        print("Failed to place one or both straddle orders.")
        return
        
    print("Orders placed! Waiting for news spike to trigger OCO (One Cancels Other)...")
    
    # Simple loop to wait for one order to trigger, then delete the other
    ticket_buy = res_buy.order
    ticket_sell = res_sell.order
    
    for _ in range(60): # Monitor for 60 seconds after news
        time.sleep(1)
        
        # Check if positions were opened (pending order triggered)
        positions = get_open_positions(magic_number=999)
        if len(positions) > 0:
            pos = positions[0]
            print(f"Order triggered! Position Type: {pos.type}")
            
            # If a buy position is open, delete the sell pending order
            if pos.type == mt5.ORDER_TYPE_BUY:
                print("Deleting Sell Stop order...")
                req = {"action": mt5.TRADE_ACTION_REMOVE, "order": ticket_sell}
                mt5.order_send(req)
                break
            elif pos.type == mt5.ORDER_TYPE_SELL:
                print("Deleting Buy Stop order...")
                req = {"action": mt5.TRADE_ACTION_REMOVE, "order": ticket_buy}
                mt5.order_send(req)
                break
                
    print("News Straddle monitoring complete.")
