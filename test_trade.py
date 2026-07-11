import os
import time
import MetaTrader5 as mt5
from dotenv import load_dotenv
from mt5_utils import connect_mt5, shutdown_mt5, calculate_position_size_by_percent

load_dotenv()
ACCOUNT = os.getenv("MT5_ACCOUNT")
PASSWORD = os.getenv("MT5_PASSWORD")
SERVER = os.getenv("MT5_SERVER")

def run_instant_demo():
    print("Connecting to MT5 for instant demo trade...")
    if not connect_mt5(ACCOUNT, PASSWORD, SERVER):
        return
        
    print("\n--- INITIATING INSTANT MARKET BUY ON XAUUSD ---")
    symbol = "XAUUSD"
    
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print("XAUUSD not found. Please check your Market Watch in MT5.")
        return
        
    point = symbol_info.point
    ask_price = mt5.symbol_info_tick(symbol).ask
    
    # Calculate Risk (500 points / $5 drop)
    sl = ask_price - (500 * point) 
    risk = ask_price - sl
    tp = ask_price + (3 * risk) # 1:3 Hard target
    
    # We will use the absolute minimum lot size (0.01) just for this test 
    # to guarantee your broker accepts it and you can watch the trade manager work!
    lots = 0.01 
    
    print(f"Using Minimum Lot Size for Test: {lots}")
    print(f"Buy Market @ {ask_price}, SL: {sl}, TP: {tp}")
    
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": float(lots),
        "type": mt5.ORDER_TYPE_BUY,
        "price": ask_price,
        "sl": float(sl),
        "tp": float(tp),
        "deviation": 20,
        "magic": 123456, # Must match the magic number the trade_manager watches!
        "comment": "Scalp Test",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    
    res = mt5.order_send(request)
    if res.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to place order: {res.retcode}")
    else:
        print("\n✅ Trade Placed Successfully!")
        print("Now, open a second terminal and run 'python main.py'.")
        print("The main bot will actively manage this open trade and try to take half-profits at 1:2!")
    
    shutdown_mt5()

if __name__ == "__main__":
    run_instant_demo()
