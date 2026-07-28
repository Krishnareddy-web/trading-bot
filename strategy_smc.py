import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from mt5_utils import get_historical_data, calculate_position_size_by_fixed_risk, get_open_positions

SYMBOLS = ["XAUUSD", "EURUSD", "GBPUSD"]
RISK_USD = 900.0
MAGIC_NUMBER = 123456

def analyze_4h_trend(symbol):
    """
    Determines 4H market structure trend.
    Returns: 'BULLISH', 'BEARISH', or 'NEUTRAL'
    """
    df = get_historical_data(symbol, mt5.TIMEFRAME_H4, 60)
    if df is None or len(df) < 20:
        return 'NEUTRAL'

    # Determine swing highs and swing lows (3-bar fractal)
    df['is_high'] = (df['high'] > df['high'].shift(1)) & (df['high'] > df['high'].shift(-1)) & \
                    (df['high'] > df['high'].shift(2)) & (df['high'] > df['high'].shift(-2))
    df['is_low'] = (df['low'] < df['low'].shift(1)) & (df['low'] < df['low'].shift(-1)) & \
                   (df['low'] < df['low'].shift(2)) & (df['low'] < df['low'].shift(-2))

    highs = df[df['is_high']]['high'].values
    lows = df[df['is_low']]['low'].values

    if len(highs) < 2 or len(lows) < 2:
        # Fallback to 50 EMA trend direction if fractals are sparse
        ema50 = df['close'].ewm(span=50).mean().iloc[-1]
        last_close = df['close'].iloc[-1]
        return 'BULLISH' if last_close > ema50 else 'BEARISH'

    # Check Higher Highs + Higher Lows for Bullish
    if highs[-1] > highs[-2] and lows[-1] > lows[-2]:
        return 'BULLISH'
    # Check Lower Highs + Lower Lows for Bearish
    elif highs[-1] < highs[-2] and lows[-1] < lows[-2]:
        return 'BEARISH'
    else:
        # Secondary check: price relative to 50 EMA
        ema50 = df['close'].ewm(span=50).mean().iloc[-1]
        return 'BULLISH' if df['close'].iloc[-1] > ema50 else 'BEARISH'

def find_1h_fresh_zones(symbol):
    """
    Identifies 1H Order Blocks & Supply/Demand zones.
    Returns list of unmitigated bullish and bearish zones.
    """
    df = get_historical_data(symbol, mt5.TIMEFRAME_H1, 100)
    if df is None or len(df) < 30:
        return [], []

    df['body'] = abs(df['close'] - df['open'])
    df['atr'] = (df['high'] - df['low']).rolling(14).mean()
    df['impulsive'] = df['body'] > (df['atr'] * 1.3)

    bullish_zones = []
    bearish_zones = []

    for i in range(5, len(df) - 2):
        if df['impulsive'].iloc[i]:
            # Bullish Impulse -> Find last down candle (Order Block / Demand Zone)
            if df['close'].iloc[i] > df['open'].iloc[i]:
                for j in range(i - 1, max(-1, i - 5), -1):
                    if df['close'].iloc[j] < df['open'].iloc[j]:
                        ob_low = df['low'].iloc[j]
                        ob_high = df['high'].iloc[j]
                        # Check if zone is unmitigated (fresh) by subsequent candles
                        future_lows = df['low'].iloc[j + 1:]
                        if (future_lows > ob_low).all():
                            bullish_zones.append({'high': ob_high, 'low': ob_low, 'time': df['time'].iloc[j]})
                        break
            # Bearish Impulse -> Find last up candle (Order Block / Supply Zone)
            elif df['close'].iloc[i] < df['open'].iloc[i]:
                for j in range(i - 1, max(-1, i - 5), -1):
                    if df['close'].iloc[j] > df['open'].iloc[j]:
                        ob_low = df['low'].iloc[j]
                        ob_high = df['high'].iloc[j]
                        future_highs = df['high'].iloc[j + 1:]
                        if (future_highs < ob_high).all():
                            bearish_zones.append({'high': ob_high, 'low': ob_low, 'time': df['time'].iloc[j]})
                        break

    return bullish_zones, bearish_zones

def check_5m_sniper_confirmation(symbol, zone_type, zone):
    """
    Evaluates 5M Confirmation Checklist:
    1. Liquidity Sweep on 5M
    2. CHOCH / BOS on 5M
    3. Strong Engulfing / Rejection Candle Close on 5M
    """
    df = get_historical_data(symbol, mt5.TIMEFRAME_M5, 40)
    if df is None or len(df) < 15:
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

    # 2. Liquidity Sweep Check on 5M (last 10 candles)
    recent = df.iloc[-12:-2]
    prev_low = recent['low'].min()
    prev_high = recent['high'].max()

    confirmed_candle = df.iloc[-2]  # Completed 5M candle

    if zone_type == 'BULLISH':
        # Sweep: candle low dipped below prev_low, but closed above or in zone
        liquidity_swept = confirmed_candle['low'] <= prev_low
        # CHOCH: close > previous candle high
        choch = confirmed_candle['close'] > df['high'].iloc[-3]
        # Engulfing / Pinbar Rejection: green candle with body or bottom wick rejection
        lower_wick = min(confirmed_candle['open'], confirmed_candle['close']) - confirmed_candle['low']
        candle_range = confirmed_candle['high'] - confirmed_candle['low']
        is_rejection = (confirmed_candle['close'] > confirmed_candle['open']) and (lower_wick >= candle_range * 0.35)

        if liquidity_swept and choch and is_rejection:
            sl = confirmed_candle['low'] - (mt5.symbol_info(symbol).point * 30)  # 3 pips buffer
            return True, sl

    elif zone_type == 'BEARISH':
        liquidity_swept = confirmed_candle['high'] >= prev_high
        choch = confirmed_candle['close'] < df['low'].iloc[-3]
        upper_wick = confirmed_candle['high'] - max(confirmed_candle['open'], confirmed_candle['close'])
        candle_range = confirmed_candle['high'] - confirmed_candle['low']
        is_rejection = (confirmed_candle['close'] < confirmed_candle['open']) and (upper_wick >= candle_range * 0.35)

        if liquidity_swept and choch and is_rejection:
            sl = confirmed_candle['high'] + (mt5.symbol_info(symbol).point * 30)  # 3 pips buffer
            return True, sl

    return False, 0.0

def run_smc_strategy():
    """
    Executes the Institutional SMC Order Block & Supply/Demand Strategy across symbols.
    """
    print(f"Scanning symbols for Institutional SMC Setups: {SYMBOLS}")

    for symbol in SYMBOLS:
        # Safety Check: Don't place trade if a position is already open for this symbol
        if len(get_open_positions(MAGIC_NUMBER)) > 0:
            continue

        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None or not symbol_info.visible:
            mt5.symbol_select(symbol, True)

        # Step 1: Identify 4H Trend
        trend_4h = analyze_4h_trend(symbol)
        print(f"[{symbol}] 4H Structure Trend: {trend_4h}")

        if trend_4h == 'NEUTRAL':
            continue

        # Step 2: Find 1H Fresh Order Blocks & Supply/Demand Zones
        bull_zones, bear_zones = find_1h_fresh_zones(symbol)

        # Step 3 & 4: Confirmation Checklist on 5M
        if trend_4h == 'BULLISH' and len(bull_zones) > 0:
            for zone in bull_zones[-2:]:  # Check most recent fresh zones
                confirmed, sl = check_5m_sniper_confirmation(symbol, 'BULLISH', zone)
                if confirmed:
                    entry = mt5.symbol_info_tick(symbol).ask
                    risk_distance = entry - sl
                    tp = entry + (2.0 * risk_distance)  # Strict 1:2 R:R ($1,800 profit)

                    lots = calculate_position_size_by_fixed_risk(symbol, sl, entry, RISK_USD)

                    print(f"🎯 [{symbol}] SMC BULLISH SNIPER ENTRY! Buy @ {entry}, SL: {sl}, TP: {tp}, Lots: {lots}")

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
                        "comment": "SMC OrderBlock Buy",
                        "type_time": mt5.ORDER_TIME_GTC,
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    res = mt5.order_send(request)
                    if res.retcode == mt5.TRADE_RETCODE_DONE:
                        print(f"✅ Order Placed Successfully! Ticket: {res.order}")
                    else:
                        print(f"❌ Order Failed: {res.retcode}")
                    break

        elif trend_4h == 'BEARISH' and len(bear_zones) > 0:
            for zone in bear_zones[-2:]:
                confirmed, sl = check_5m_sniper_confirmation(symbol, 'BEARISH', zone)
                if confirmed:
                    entry = mt5.symbol_info_tick(symbol).bid
                    risk_distance = sl - entry
                    tp = entry - (2.0 * risk_distance)  # Strict 1:2 R:R ($1,800 profit)

                    lots = calculate_position_size_by_fixed_risk(symbol, sl, entry, RISK_USD)

                    print(f"🎯 [{symbol}] SMC BEARISH SNIPER ENTRY! Sell @ {entry}, SL: {sl}, TP: {tp}, Lots: {lots}")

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
                        "comment": "SMC OrderBlock Sell",
                        "type_time": mt5.ORDER_TIME_GTC,
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    res = mt5.order_send(request)
                    if res.retcode == mt5.TRADE_RETCODE_DONE:
                        print(f"✅ Order Placed Successfully! Ticket: {res.order}")
                    else:
                        print(f"❌ Order Failed: {res.retcode}")
                    break
