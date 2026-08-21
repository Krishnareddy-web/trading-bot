import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from mt5_utils import get_historical_data, calculate_position_size_by_fixed_risk, get_open_positions

SYMBOLS = ["XAUUSD", "EURUSD", "GBPUSD"]
RISK_USD = 900.0
MAGIC_NUMBER = 123456

def calculate_rsi(prices, period=14):
    """Calculates RSI indicator for momentum confirmation."""
    delta = prices.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def analyze_htf_trend(symbol):
    """
    Analyzes Higher Timeframe (1H & 15M) market structure to establish directional bias.
    Returns: 'BULLISH', 'BEARISH', or 'NEUTRAL'
    """
    df = get_historical_data(symbol, mt5.TIMEFRAME_H1, 60)
    if df is None or len(df) < 20:
        return 'NEUTRAL'

    df['is_high'] = (df['high'] > df['high'].shift(1)) & (df['high'] > df['high'].shift(-1)) & \
                    (df['high'] > df['high'].shift(2)) & (df['high'] > df['high'].shift(-2))
    df['is_low'] = (df['low'] < df['low'].shift(1)) & (df['low'] < df['low'].shift(-1)) & \
                   (df['low'] < df['low'].shift(2)) & (df['low'] < df['low'].shift(-2))

    highs = df[df['is_high']]['high'].values
    lows = df[df['is_low']]['low'].values

    if len(highs) < 2 or len(lows) < 2:
        ema50 = df['close'].ewm(span=50).mean().iloc[-1]
        last_close = df['close'].iloc[-1]
        return 'BULLISH' if last_close > ema50 else 'BEARISH'

    if highs[-1] > highs[-2] and lows[-1] > lows[-2]:
        return 'BULLISH'
    elif highs[-1] < highs[-2] and lows[-1] < lows[-2]:
        return 'BEARISH'
    else:
        ema50 = df['close'].ewm(span=50).mean().iloc[-1]
        return 'BULLISH' if df['close'].iloc[-1] > ema50 else 'BEARISH'

def find_htf_zones(symbol):
    """
    Identifies 15M & 1H Institutional Order Blocks & Supply/Demand zones.
    """
    timeframes = [(mt5.TIMEFRAME_H1, "1H"), (mt5.TIMEFRAME_M15, "15M")]
    bullish_zones = []
    bearish_zones = []

    for tf_const, tf_name in timeframes:
        df = get_historical_data(symbol, tf_const, 100)
        if df is None or len(df) < 30:
            continue

        df['body'] = abs(df['close'] - df['open'])
        df['atr'] = (df['high'] - df['low']).rolling(14).mean()
        df['impulsive'] = df['body'] > (df['atr'] * 1.3)

        for i in range(5, len(df) - 2):
            if df['impulsive'].iloc[i]:
                # Bullish Impulse -> Order Block / Demand Zone
                if df['close'].iloc[i] > df['open'].iloc[i]:
                    for j in range(i - 1, max(-1, i - 5), -1):
                        if df['close'].iloc[j] < df['open'].iloc[j]:
                            ob_low = df['low'].iloc[j]
                            ob_high = df['high'].iloc[j]
                            future_lows = df['low'].iloc[j + 1:]
                            if (future_lows > ob_low).all():
                                bullish_zones.append({'high': ob_high, 'low': ob_low, 'tf': tf_name, 'time': df['time'].iloc[j]})
                            break
                # Bearish Impulse -> Order Block / Supply Zone
                elif df['close'].iloc[i] < df['open'].iloc[i]:
                    for j in range(i - 1, max(-1, i - 5), -1):
                        if df['close'].iloc[j] > df['open'].iloc[j]:
                            ob_low = df['low'].iloc[j]
                            ob_high = df['high'].iloc[j]
                            future_highs = df['high'].iloc[j + 1:]
                            if (future_highs < ob_high).all():
                                bearish_zones.append({'high': ob_high, 'low': ob_low, 'tf': tf_name, 'time': df['time'].iloc[j]})
                            break

    return bullish_zones, bearish_zones

def check_1m_refined_ob_confirmation(symbol, zone_type, htf_zone):
    """
    Evaluates 1M Refined Order Block Rules:
    1. Price touches 15M/1H HTF Zone
    2. 1M Change of Character (CHoCH) - market structure break
    3. Identifies the Refined 1M Order Block (last opposite candle starting the CHoCH)
    4. Calculates entry at 1M OB edge / midpoint with tight SL below extreme
    """
    df = get_historical_data(symbol, mt5.TIMEFRAME_M1, 60)
    if df is None or len(df) < 25:
        return False, 0.0, 0.0, 0.0

    current_tick = mt5.symbol_info_tick(symbol)
    if current_tick is None:
        return False, 0.0, 0.0, 0.0

    current_price = current_tick.ask if zone_type == 'BULLISH' else current_tick.bid

    # 1. Price Must Be Touching HTF Zone (15M / 1H)
    if zone_type == 'BULLISH':
        if not (htf_zone['low'] <= current_price <= htf_zone['high'] + (current_price * 0.0015)):
            return False, 0.0, 0.0, 0.0
    else:
        if not (htf_zone['low'] - (current_price * 0.0015) <= current_price <= htf_zone['high']):
            return False, 0.0, 0.0, 0.0

    # 2. Check 1M Change of Character (CHoCH)
    recent = df.iloc[-15:-2]
    confirmed_candle = df.iloc[-2]  # Completed 1M candle

    if zone_type == 'BULLISH':
        recent_high = recent['high'].max()
        choch_occurred = confirmed_candle['close'] > recent_high or confirmed_candle['close'] > df['high'].iloc[-3]

        if choch_occurred:
            # 3. Identify Refined 1M Order Block (last bearish candle before the 1M impulse)
            for k in range(len(df) - 2, len(df) - 10, -1):
                if df['close'].iloc[k] < df['open'].iloc[k]:  # Last bearish candle
                    ob_1m_low = df['low'].iloc[k]
                    ob_1m_high = df['high'].iloc[k]
                    ob_1m_midpoint = (ob_1m_low + ob_1m_high) / 2.0

                    # 4. Entry at 1M OB Edge / Midpoint, SL 2 pips below 1M OB Low
                    point = mt5.symbol_info(symbol).point
                    sl = ob_1m_low - (point * 20)  # 2 pips buffer
                    entry_price = ob_1m_high       # Edge of 1M OB
                    return True, entry_price, sl, ob_1m_midpoint

    elif zone_type == 'BEARISH':
        recent_low = recent['low'].min()
        choch_occurred = confirmed_candle['close'] < recent_low or confirmed_candle['close'] < df['low'].iloc[-3]

        if choch_occurred:
            # Last bullish candle before the 1M bearish impulse
            for k in range(len(df) - 2, len(df) - 10, -1):
                if df['close'].iloc[k] > df['open'].iloc[k]:  # Last bullish candle
                    ob_1m_low = df['low'].iloc[k]
                    ob_1m_high = df['high'].iloc[k]
                    ob_1m_midpoint = (ob_1m_low + ob_1m_high) / 2.0

                    point = mt5.symbol_info(symbol).point
                    sl = ob_1m_high + (point * 20)  # 2 pips buffer
                    entry_price = ob_1m_low        # Edge of 1M OB
                    return True, entry_price, sl, ob_1m_midpoint

    return False, 0.0, 0.0, 0.0

def run_smc_strategy():
    """
    Executes the 1-Minute Refined Order Block SMC Strategy across symbols.
    """
    print(f"Scanning symbols for 1M Refined Order Block Setups: {SYMBOLS}")

    for symbol in SYMBOLS:
        if len(get_open_positions(MAGIC_NUMBER)) > 0:
            print(f"[{symbol}] Trade already open. Skipping scan.")
            continue

        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None or not symbol_info.visible:
            mt5.symbol_select(symbol, True)

        # Step 1: HTF Directional Bias
        htf_bias = analyze_htf_trend(symbol)

        if htf_bias == 'NEUTRAL':
            continue

        # Step 2: Find 15M & 1H HTF Order Blocks
        bull_zones, bear_zones = find_htf_zones(symbol)
        active_zones = bull_zones if htf_bias == 'BULLISH' else bear_zones
        print(f"[{symbol}] Bias: {htf_bias} | 15M/1H HTF Zones: {len(active_zones)}")

        if len(active_zones) == 0:
            print(f"[{symbol}] 1M Refined OB Scan: Waiting for price to touch 15M/1H HTF Zone...")
            continue

        # Step 3 & 4: 1M CHoCH & Refined 1M Order Block Execution
        if htf_bias == 'BULLISH' and len(bull_zones) > 0:
            for zone in bull_zones[-3:]:
                tf_label = zone['tf']
                print(f"[{symbol}] Price in {tf_label} Demand Zone [{zone['low']:.5f} - {zone['high']:.5f}]. Checking 1M CHoCH & Refined OB...")
                confirmed, entry_price, sl, midpoint = check_1m_refined_ob_confirmation(symbol, 'BULLISH', zone)
                if confirmed:
                    current_ask = mt5.symbol_info_tick(symbol).ask
                    entry = current_ask
                    risk_distance = entry - sl
                    tp = entry + (2.0 * risk_distance)  # Strict 1:2 R:R ($1,800 profit)

                    lots = calculate_position_size_by_fixed_risk(symbol, sl, entry, RISK_USD)

                    print(f"🎯 [{symbol}] 1M REFINED OB SNIPER ENTRY! Buy @ {entry:.5f}, SL: {sl:.5f}, TP: {tp:.5f}, Lots: {lots}")

                    request = {
                        "action": mt5.TRADE_ACTION_DEAL,
                        "symbol": symbol,
                        "volume": float(lots),
                        "type": mt5.ORDER_TYPE_BUY,
                        "price": float(entry),
                        "sl": float(sl),
                        "tp": float(tp),
                        "deviation": 20,
                        "magic": MAGIC_NUMBER,
                        "comment": f"1M Refined OB ({tf_label})",
                        "type_time": mt5.ORDER_TIME_GTC,
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    res = mt5.order_send(request)
                    if res.retcode == mt5.TRADE_RETCODE_DONE:
                        print(f"✅ 1M Refined OB Order Placed Successfully! Ticket: {res.order}")
                    else:
                        print(f"❌ Order Failed: {res.retcode}")
                    break

        elif htf_bias == 'BEARISH' and len(bear_zones) > 0:
            for zone in bear_zones[-3:]:
                tf_label = zone['tf']
                print(f"[{symbol}] Price in {tf_label} Supply Zone [{zone['low']:.5f} - {zone['high']:.5f}]. Checking 1M CHoCH & Refined OB...")
                confirmed, entry_price, sl, midpoint = check_1m_refined_ob_confirmation(symbol, 'BEARISH', zone)
                if confirmed:
                    current_bid = mt5.symbol_info_tick(symbol).bid
                    entry = current_bid
                    risk_distance = sl - entry
                    tp = entry - (2.0 * risk_distance)  # Strict 1:2 R:R ($1,800 profit)

                    lots = calculate_position_size_by_fixed_risk(symbol, sl, entry, RISK_USD)

                    print(f"🎯 [{symbol}] 1M REFINED OB SNIPER ENTRY! Sell @ {entry:.5f}, SL: {sl:.5f}, TP: {tp:.5f}, Lots: {lots}")

                    request = {
                        "action": mt5.TRADE_ACTION_DEAL,
                        "symbol": symbol,
                        "volume": float(lots),
                        "type": mt5.ORDER_TYPE_SELL,
                        "price": float(entry),
                        "sl": float(sl),
                        "tp": float(tp),
                        "deviation": 20,
                        "magic": MAGIC_NUMBER,
                        "comment": f"1M Refined OB ({tf_label})",
                        "type_time": mt5.ORDER_TIME_GTC,
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    res = mt5.order_send(request)
                    if res.retcode == mt5.TRADE_RETCODE_DONE:
                        print(f"✅ 1M Refined OB Order Placed Successfully! Ticket: {res.order}")
                    else:
                        print(f"❌ Order Failed: {res.retcode}")
                    break
