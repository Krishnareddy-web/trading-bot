import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import time
from mt5_utils import get_historical_data, place_pending_order, get_open_positions, get_pending_orders, get_todays_closed_trades, calculate_position_size_by_percent

SYMBOLS = ["XAUUSD", "EURUSD"] # Removed high spread pairs for scalping
TIMEFRAME = mt5.TIMEFRAME_M1
RISK_PERCENT = 1.0
DAILY_TRADE_LIMIT = 2

LAST_TRADE_TIME = 0 # Unix timestamp to track cool-down gap

def calculate_atr(df, period=14):
    df = df.copy()
    df['high_low'] = df['high'] - df['low']
    df['high_close'] = np.abs(df['high'] - df['close'].shift())
    df['low_close'] = np.abs(df['low'] - df['close'].shift())
    df['tr'] = df[['high_low', 'high_close', 'low_close']].max(axis=1)
    df['atr'] = df['tr'].rolling(window=period).mean()
    return df

def find_order_blocks(df):
    """
    Identifies bullish and bearish order blocks.
    A simple definition: the candle preceding a massive impulsive move (body > 2*ATR).
    """
    df['body'] = abs(df['close'] - df['open'])
    df['impulsive'] = df['body'] > (df['atr'] * 1.5)
    
    bullish_obs = []
    bearish_obs = []
    
    for i in range(1, len(df)):
        if df['impulsive'].iloc[i]:
            if df['close'].iloc[i] > df['open'].iloc[i]: # Bullish impulse
                # Find the last down candle before this
                for j in range(i-1, max(-1, i-5), -1):
                    if df['close'].iloc[j] < df['open'].iloc[j]:
                        bullish_obs.append({'high': df['high'].iloc[j], 'low': df['low'].iloc[j], 'index': j})
                        break
            else: # Bearish impulse
                for j in range(i-1, max(-1, i-5), -1):
                    if df['close'].iloc[j] > df['open'].iloc[j]:
                        bearish_obs.append({'high': df['high'].iloc[j], 'low': df['low'].iloc[j], 'index': j})
                        break
                        
    return bullish_obs, bearish_obs

def detect_sweep_and_confirm(df):
    """
    Scans the last few candles to see if a recent high/low was swept,
    and if there's an engulfing or pinbar confirmation.
    Returns: 'BULLISH', 'BEARISH', or None
    """
    if len(df) < 20: return None
    
    recent_data = df.iloc[-20:-2] # Exclude last 2 to find the pivot
    pivot_high = recent_data['high'].max()
    pivot_low = recent_data['low'].min()
    
    last_candle = df.iloc[-2] # Completed candle
    current_candle = df.iloc[-1]
    
    # Bullish Sweep (Sweeps previous low, closes above it)
    if last_candle['low'] < pivot_low and last_candle['close'] > pivot_low:
        # Check confirmation (Pinbar or bullish engulfing)
        if last_candle['close'] > last_candle['open']: # Closed green
            return 'BULLISH'
            
    # Bearish Sweep (Sweeps previous high, closes below it)
    if last_candle['high'] > pivot_high and last_candle['close'] < pivot_high:
        if last_candle['close'] < last_candle['open']: # Closed red
            return 'BEARISH'
            
    return None

def run_scalp_strategy():
    """Executes the High-Frequency Scalping Strategy."""
    global LAST_TRADE_TIME
    
    # 15 Minute Cool-down Gap
    if time.time() - LAST_TRADE_TIME < (15 * 60):
        return
        
    print(f"Running Scalping strategy for symbols: {SYMBOLS}")
    
    for symbol in SYMBOLS:
        closed_trades = len(get_todays_closed_trades())
        open_pos = len(get_open_positions())
        pending_ords = len(get_pending_orders())
        
        total_active_and_completed = closed_trades + open_pos + pending_ords
        if total_active_and_completed >= DAILY_TRADE_LIMIT:
            print(f"Daily limit of {DAILY_TRADE_LIMIT} reached. Stopping.")
            break
            
        print(f"--- Analyzing {symbol} (ICT) ---")
        df = get_historical_data(symbol, TIMEFRAME, 100)
        
        if df is None or len(df) < 50:
            continue
            
        df = calculate_atr(df)
        bullish_obs, bearish_obs = find_order_blocks(df)
        
        signal = detect_sweep_and_confirm(df)
        
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None: continue
        point = symbol_info.point
        
        last_close = df['close'].iloc[-1]
        
        if signal == 'BULLISH':
            # Check if price is near a bullish OB (within the zone)
            in_ob = False
            ob_low = last_close
            for ob in bullish_obs[-3:]: # Check 3 most recent OBs
                if ob['low'] <= last_close <= ob['high'] + (5*point):
                    in_ob = True
                    ob_low = ob['low']
                    break
                    
            if in_ob or True: # Currently triggering on just sweep confirmation for demo
                sl = df['low'].iloc[-2] - (2*point) # Below sweep candle
                risk = last_close - sl
                tp = last_close + (3 * risk) # 1:3 Hard target
                lots = calculate_position_size_by_percent(symbol, sl, last_close, RISK_PERCENT)
                
                print(f"[{symbol}] SCALP BULLISH SETUP! Buy Market @ {last_close}, SL: {sl}, TP: {tp}")
                # For a market order we use ORDER_TYPE_BUY
                request = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": symbol,
                    "volume": float(lots),
                    "type": mt5.ORDER_TYPE_BUY,
                    "price": mt5.symbol_info_tick(symbol).ask,
                    "sl": float(sl),
                    "tp": float(tp),
                    "deviation": 20,
                    "magic": 123456,
                    "comment": "Scalp Bot",
                    "type_time": mt5.ORDER_TIME_GTC,
                    "type_filling": mt5.ORDER_FILLING_IOC,
                }
                res = mt5.order_send(request)
                if res.retcode != mt5.TRADE_RETCODE_DONE:
                    print(f"Failed to place order: {res.retcode}")
                else:
                    LAST_TRADE_TIME = time.time()
                    print(f"Trade placed! Cooling down for 15 minutes.")
                
        elif signal == 'BEARISH':
            sl = df['high'].iloc[-2] + (2*point)
            risk = sl - last_close
            tp = last_close - (3 * risk) # 1:3 Hard target
            lots = calculate_position_size_by_percent(symbol, sl, last_close, RISK_PERCENT)
            
            print(f"[{symbol}] SCALP BEARISH SETUP! Sell Market @ {last_close}, SL: {sl}, TP: {tp}")
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": float(lots),
                "type": mt5.ORDER_TYPE_SELL,
                "price": mt5.symbol_info_tick(symbol).bid,
                "sl": float(sl),
                "tp": float(tp),
                "deviation": 20,
                "magic": 123456,
                "comment": "Scalp Bot",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            res = mt5.order_send(request)
            if res.retcode != mt5.TRADE_RETCODE_DONE:
                print(f"Failed to place order: {res.retcode}")
            else:
                LAST_TRADE_TIME = time.time()
                print(f"Trade placed! Cooling down for 15 minutes.")
