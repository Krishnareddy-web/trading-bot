import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime

def connect_mt5(account, password, server):
    """Initializes and connects to the MT5 terminal."""
    if not mt5.initialize(login=int(account), password=password, server=server):
        print(f"initialize() failed, error code = {mt5.last_error()}")
        return False
    
    authorized = mt5.login(int(account), password=password, server=server)
    if authorized:
        print(f"Connected to MT5 account: {account}")
        return True
    else:
        print(f"Failed to connect to MT5, error code: {mt5.last_error()}")
        return False

def shutdown_mt5():
    """Shuts down the MT5 connection."""
    mt5.shutdown()

def calculate_position_size_by_fixed_risk(symbol, sl_price, entry_price, risk_usd=900.0):
    """
    Calculates exact lot size required to risk exactly `risk_usd` ($900).
    Position Size Formula: Risk ($900) / (SL Distance in Ticks * Tick Value)
    """
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to find symbol {symbol}")
        return 0.01

    tick_size = symbol_info.trade_tick_size
    tick_value = symbol_info.trade_tick_value
    
    if tick_size == 0 or tick_value == 0:
        return 0.01

    distance_in_ticks = abs(entry_price - sl_price) / tick_size
    if distance_in_ticks == 0:
        return 0.01

    lots = risk_usd / (distance_in_ticks * tick_value)

    volume_step = symbol_info.volume_step
    lots = round(lots / volume_step) * volume_step
    lots = round(lots, 2)

    if lots < symbol_info.volume_min:
        lots = symbol_info.volume_min
    if lots > symbol_info.volume_max:
        lots = symbol_info.volume_max

    return lots

def get_historical_data(symbol, timeframe, num_candles):
    """Fetches historical OHLC data as a pandas DataFrame."""
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, num_candles)
    if rates is None:
        return None
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

def get_open_positions(magic_number=123456):
    """Returns open positions matching our bot's magic number."""
    positions = mt5.positions_get()
    if positions is None:
        return []
    return [p for p in positions if p.magic == magic_number]

def get_pending_orders(magic_number=123456):
    """Returns active pending orders matching our bot's magic number."""
    orders = mt5.orders_get()
    if orders is None:
        return []
    return [o for o in orders if o.magic == magic_number]

def get_todays_closed_trades(magic_number=123456):
    """Gets trades closed today matching our bot's magic number."""
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    history_deals = mt5.history_deals_get(today_start, datetime.now())
    if history_deals is None:
        return []
    
    # Filter for deals that closed a position (entry == 1)
    closed_deals = [d for d in history_deals if d.magic == magic_number and d.entry == 1]
    return closed_deals
