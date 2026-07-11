import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime, timezone

def connect_mt5(account, password, server):
    """Initializes and connects to the MT5 terminal."""
    # Pass credentials directly into initialize() to avoid auth errors on startup
    if not mt5.initialize(login=int(account), password=password, server=server):
        print(f"initialize() failed, error code = {mt5.last_error()}")
        return False
    
    # We still run login just to be 100% sure the active account is correct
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

def calculate_position_size_by_percent(symbol, sl_price, entry_price, risk_percent=1.0):
    """
    Calculates the exact lot size required to risk `risk_percent` of the current account balance.
    """
    account_info = mt5.account_info()
    if account_info is None:
        print("Failed to get account info")
        return 0.01
        
    balance = account_info.balance
    risk_usd = balance * (risk_percent / 100.0)
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to find symbol {symbol}")
        return 0.01
        
    # Get tick size and tick value
    tick_size = symbol_info.trade_tick_size
    tick_value = symbol_info.trade_tick_value
    
    # Calculate distance in ticks
    distance_in_ticks = abs(entry_price - sl_price) / tick_size
    
    if distance_in_ticks == 0:
        return 0.01
        
    # Calculate lot size: Risk = Lots * Distance_in_ticks * Tick_Value
    # Therefore: Lots = Risk / (Distance_in_ticks * Tick_Value)
    lots = risk_usd / (distance_in_ticks * tick_value)
    
    # Round to the symbol's step size
    volume_step = symbol_info.volume_step
    lots = round(lots / volume_step) * volume_step
    
    # Fix Python float precision issues (e.g. 17.580000000000002 -> 17.58)
    lots = round(lots, 2)
    
    # Ensure it's within min and max bounds
    if lots < symbol_info.volume_min:
        lots = symbol_info.volume_min
    if lots > symbol_info.volume_max:
        lots = symbol_info.volume_max
        
    return lots

def get_historical_data(symbol, timeframe, num_candles):
    """Fetches recent historical data as a pandas DataFrame."""
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, num_candles)
    if rates is None:
        print(f"Failed to get rates for {symbol}, error code: {mt5.last_error()}")
        return None
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

def place_pending_order(symbol, order_type, volume, price, sl, tp, magic_number=123456):
    """
    Places a Buy Stop or Sell Stop order.
    order_type should be mt5.ORDER_TYPE_BUY_STOP or mt5.ORDER_TYPE_SELL_STOP
    """
    point = mt5.symbol_info(symbol).point
    
    request = {
        "action": mt5.TRADE_ACTION_PENDING,
        "symbol": symbol,
        "volume": float(volume),
        "type": order_type,
        "price": float(price),
        "sl": float(sl),
        "tp": float(tp),
        "deviation": 20,
        "magic": magic_number,
        "comment": "ORB Bot",
        "type_time": mt5.ORDER_TIME_DAY, # Expires at the end of the day if not triggered
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to send pending order: {result.retcode}")
        return None
    print(f"Pending order placed successfully! Ticket: {result.order}")
    return result

def get_open_positions(magic_number=123456):
    """Returns a list of open positions matching the magic number."""
    positions = mt5.positions_get()
    if positions is None:
        return []
    return [p for p in positions if p.magic == magic_number]

def get_pending_orders(magic_number=123456):
    """Returns a list of active pending orders matching the magic number."""
    orders = mt5.orders_get()
    if orders is None:
        return []
    return [o for o in orders if o.magic == magic_number]

def get_todays_closed_trades(magic_number=123456):
    """Gets trades closed today to check for wins/losses."""
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    history_deals = mt5.history_deals_get(today_start, datetime.now())
    if history_deals is None:
        return []
    
    # Filter for deals that actually closed a position and matched our bot's magic number
    # Deal entry 1 means it's an OUT deal (closing a position)
    closed_deals = [d for d in history_deals if d.magic == magic_number and d.entry == 1]
    return closed_deals
