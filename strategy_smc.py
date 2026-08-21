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

def analyze_4h_trend(symbol):
    """
    Determines 4H market structure trend.
    Returns: 'BULLISH', 'BEARISH', or 'NEUTRAL'
    """
    df = get_historical_data(symbol, mt5.TIMEFRAME_H4, 60)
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

def find_multi_tf_fresh_zones(symbol):
    """
    Identifies fresh, unmitigated Order Blocks & Supply/Demand zones
    across 15M, 1H, and 4H timeframes.
    """
    timeframes = [
        (mt5.TIMEFRAME_H4, "4H"),
        (mt5.TIMEFRAME_H1, "1H"),
        (mt5.TIMEFRAME_M15, "15M")
    ]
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

def check_1m_sniper_confirmation(symbol, zone_type, zone):
    """
    Evaluates 1M High-Win-Rate (70%+) Sniper Confirmation Checklist:
    1. Price inside/touching 15M+ zone
    2. 1M Liquidity Sweep (sweeps recent 1M swing high/low)
    3. 1M CHOCH / BOS (1M candle close breaks structure)
    4. 40%+ Wick Rejection / Engulfing Candle Close
    5. RSI Momentum Confirmation
    """
    df = get_historical_data(symbol, mt5.TIMEFRAME_M1, 60)
    if df is None or len(df) < 25:
        return False, 0.0

    current_tick = mt5.symbol_info_tick(symbol)
    if current_tick is None:
        return False, 0.0

    current_price = current_tick.ask if zone_type == 'BULLISH' else current_tick.bid

    # 1. Price Must Be Visiting Zone
    if zone_type == 'BULLISH':
        if not (zone['low'] <= current_price <= zone['high'] + (current_price * 0.0015)):
            return False, 0.0
    else:
        if not (zone['low'] - (current_price * 0.0015) <= current_price <= zone['high']):
            return False, 0.0

    # 2. 1M Liquidity Sweep Check (last 15 candles)
    recent = df.iloc[-15:-2]
    prev_low = recent['low'].min()
    prev_high = recent['high'].max()

    confirmed_candle = df.iloc[-2]  # Completed 1M candle

    # Calculate RSI on 1M
    rsi_series = calculate_rsi(df['close'], 14)
    current_rsi = rsi_series.iloc[-2]

    if zone_type == 'BULLISH':
        liquidity_swept = confirmed_candle['low'] <= prev_low
        choch = confirmed_candle['close'] > df['high'].iloc[-3]
        lower_wick = min(confirmed_candle['open'], confirmed_candle['close']) - confirmed_candle['low']
        candle_range = confirmed_candle['high'] - confirmed_candle['low']
        is_rejection = (confirmed_candle['close'] > confirmed_candle['open']) and (candle_range > 0) and (lower_wick / candle_range >= 0.40)
        rsi_valid = current_rsi < 50

        if liquidity_swept and choch and is_rejection and rsi_valid:
            sl = confirmed_candle['low'] - (mt5.symbol_info(symbol).point * 20)  # 2 pips buffer
            return True, sl

    elif zone_type == 'BEARISH':
        liquidity_swept = confirmed_candle['high'] >= prev_high
        choch = confirmed_candle['close'] < df['low'].iloc[-3]
        upper_wick = confirmed_candle['high'] - max(confirmed_candle['open'], confirmed_candle['close'])
        candle_range = confirmed_candle['high'] - confirmed_candle['low']
        is_rejection = (confirmed_candle['close'] < confirmed_candle['open']) and (candle_range > 0) and (upper_wick / candle_range >= 0.40)
        rsi_valid = current_rsi > 50

        if liquidity_swept and choch and is_rejection and rsi_valid:
            sl = confirmed_candle['high'] + (mt5.symbol_info(symbol).point * 20)  # 2 pips buffer
            return True, sl

    return False, 0.0

def run_smc_strategy():
    """
    Executes the 1-Minute Multi-Timeframe (15M+) Sniper SMC Strategy across symbols.
    """
    print(f"Scanning symbols for Multi-TF (15M+) 1M High-Win-Rate Sniper Setups: {SYMBOLS}")

    for symbol in SYMBOLS:
        if len(get_open_positions(MAGIC_NUMBER)) > 0:
            print(f"[{symbol}] Trade already open. Skipping scan.")
            continue

        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None or not symbol_info.visible:
            mt5.symbol_select(symbol, True)

        # Step 1: Identify 4H Trend
        trend_4h = analyze_4h_trend(symbol)

        if trend_4h == 'NEUTRAL':
            continue

        # Step 2: Find Multi-Timeframe (15M, 1H, 4H) Fresh Order Blocks & Supply/Demand Zones
        bull_zones, bear_zones = find_multi_tf_fresh_zones(symbol)
        active_zones = bull_zones if trend_4h == 'BULLISH' else bear_zones
        print(f"[{symbol}] 4H: {trend_4h} | Multi-TF (15M+) Fresh Zones: {len(active_zones)}")

        if len(active_zones) == 0:
            print(f"[{symbol}] 1M Sniper Scan: Waiting for new 15M/1H/4H Order Block / S&D Zone to form...")
            continue

        # Step 3 & 4: 1M Confirmation Checklist
        if trend_4h == 'BULLISH' and len(bull_zones) > 0:
            for zone in bull_zones[-3:]:
                tf_label = zone['tf']
                print(f"[{symbol}] Checking 1M Liquidity Sweep & CHOCH inside {tf_label} Demand Zone [{zone['low']:.5f} - {zone['high']:.5f}]...")
                confirmed, sl = check_1m_sniper_confirmation(symbol, 'BULLISH', zone)
                if confirmed:
                    entry = mt5.symbol_info_tick(symbol).ask
                    risk_distance = entry - sl
                    tp = entry + (2.0 * risk_distance)  # Strict 1:2 R:R ($1,800 profit)

                    lots = calculate_position_size_by_fixed_risk(symbol, sl, entry, RISK_USD)

                    print(f"🎯 [{symbol}] 1M BULLISH SNIPER ENTRY ({tf_label} Zone)! Buy @ {entry}, SL: {sl}, TP: {tp}, Lots: {lots}")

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
                        "comment": f"1M SMC Sniper Buy ({tf_label})",
                        "type_time": mt5.ORDER_TIME_GTC,
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    res = mt5.order_send(request)
                    if res.retcode == mt5.TRADE_RETCODE_DONE:
                        print(f"✅ 1M Sniper Order Placed Successfully! Ticket: {res.order}")
                    else:
                        print(f"❌ Order Failed: {res.retcode}")
                    break

        elif trend_4h == 'BEARISH' and len(bear_zones) > 0:
            for zone in bear_zones[-3:]:
                tf_label = zone['tf']
                print(f"[{symbol}] Checking 1M Liquidity Sweep & CHOCH inside {tf_label} Supply Zone [{zone['low']:.5f} - {zone['high']:.5f}]...")
                confirmed, sl = check_1m_sniper_confirmation(symbol, 'BEARISH', zone)
                if confirmed:
                    entry = mt5.symbol_info_tick(symbol).bid
                    risk_distance = sl - entry
                    tp = entry - (2.0 * risk_distance)  # Strict 1:2 R:R ($1,800 profit)

                    lots = calculate_position_size_by_fixed_risk(symbol, sl, entry, RISK_USD)

                    print(f"🎯 [{symbol}] 1M BEARISH SNIPER ENTRY ({tf_label} Zone)! Sell @ {entry}, SL: {sl}, TP: {tp}, Lots: {lots}")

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
                        "comment": f"1M SMC Sniper Sell ({tf_label})",
                        "type_time": mt5.ORDER_TIME_GTC,
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    res = mt5.order_send(request)
                    if res.retcode == mt5.TRADE_RETCODE_DONE:
                        print(f"✅ 1M Sniper Order Placed Successfully! Ticket: {res.order}")
                    else:
                        print(f"❌ Order Failed: {res.retcode}")
                    break
