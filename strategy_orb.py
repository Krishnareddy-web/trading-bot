import MetaTrader5 as mt5
import pandas as pd
from mt5_utils import get_historical_data, place_pending_order, get_open_positions, get_pending_orders, get_todays_closed_trades
from risk_manager import RiskManager

# Configuration for the strategy
SYMBOLS = ["XAUUSD", "BTCUSD", "EURUSD", "GBPUSD"]
TIMEFRAME = mt5.TIMEFRAME_M5
RISK_PERCENT = 1.0
DAILY_TRADE_LIMIT = 2

def calculate_position_size(symbol, sl_pips, risk_percent=1.0):
    """
    Very simplified position sizing. 
    In a real bot, you'd calculate this based on account equity, tick value, etc.
    For this demo, we'll return a fixed lot size.
    """
    return 0.1 # 0.1 lots

def run_orb_strategy():
    """
    Executes the Opening Range Breakout analysis for a list of symbols.
    """
    print(f"Running ORB strategy for symbols: {SYMBOLS}")
    
    for symbol in SYMBOLS:
        # Check active limits before processing each symbol to ensure we don't exceed the 2 trade limit
        closed_trades = len(get_todays_closed_trades())
        open_pos = len(get_open_positions())
        pending_ords = len(get_pending_orders())
        
        total_active_and_completed = closed_trades + open_pos + pending_ords
        if total_active_and_completed >= DAILY_TRADE_LIMIT:
            print(f"Daily limit of {DAILY_TRADE_LIMIT} reached (Including pending/open/closed). Stopping symbol scan.")
            break
            
        print(f"--- Analyzing {symbol} ---")
        
        # Get the last 30 minutes of data (6 candles on M5) for the range
        # Plus some extra candles for the SMA calculation to determine trend
        df = get_historical_data(symbol, TIMEFRAME, 50)
        
        if df is None or len(df) < 50:
            print(f"Not enough data to run strategy for {symbol}.")
            continue
            
        # Calculate a simple 50-period SMA for trend filter
        df['sma_50'] = df['close'].rolling(window=50).mean()
        current_trend = "UP" if df['close'].iloc[-1] > df['sma_50'].iloc[-1] else "DOWN"
        
        # Define the opening range based on the last 6 completed candles
        range_data = df.iloc[-7:-1] 
        
        range_high = range_data['high'].max()
        range_low = range_data['low'].min()
        
        print(f"{symbol} -> Range High: {range_high}, Range Low: {range_low}, Trend: {current_trend}")
        
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            print(f"Symbol {symbol} not found in MT5.")
            continue
            
        point = symbol_info.point
        
        # Place pending orders based on the trend
        if current_trend == "UP":
            entry_price = range_high + (2 * point) # Add a small buffer
            sl = range_low
            risk_dist = entry_price - sl
            tp = entry_price + (2 * risk_dist) # 2x Risk
            
            lot_size = calculate_position_size(symbol, risk_dist)
            print(f"Placing BUY STOP for {symbol} at {entry_price}, SL: {sl}, TP: {tp}")
            place_pending_order(symbol, mt5.ORDER_TYPE_BUY_STOP, lot_size, entry_price, sl, tp)
            
        elif current_trend == "DOWN":
            entry_price = range_low - (2 * point)
            sl = range_high
            risk_dist = sl - entry_price
            tp = entry_price - (2 * risk_dist)
            
            lot_size = calculate_position_size(symbol, risk_dist)
            print(f"Placing SELL STOP for {symbol} at {entry_price}, SL: {sl}, TP: {tp}")
            place_pending_order(symbol, mt5.ORDER_TYPE_SELL_STOP, lot_size, entry_price, sl, tp)
