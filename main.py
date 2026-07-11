import os
import time
import schedule
from dotenv import load_dotenv

from mt5_utils import connect_mt5, shutdown_mt5
from risk_manager import RiskManager
from strategy_scalp import run_scalp_strategy
from news_straddle import run_news_straddle
from trade_manager import manage_open_trades

load_dotenv()

ACCOUNT = os.getenv("MT5_ACCOUNT")
PASSWORD = os.getenv("MT5_PASSWORD")
SERVER = os.getenv("MT5_SERVER")

risk_manager = RiskManager(daily_trade_limit=2)

def scalp_job():
    print("Scanning M1 chart for Scalp setups...")
    state = risk_manager.evaluate_trading_state()
    
    if state["day_locked"]:
        print("Day is locked (Max trades hit, or Win/Loss achieved). Skipping trade.")
        return
        
    run_scalp_strategy()

def news_job(symbol="EURUSD"):
    print(f"Running News Straddle for {symbol}!")
    run_news_straddle(symbol, risk_percent=1.0)

def main():
    print("Starting Extreme Scalping & Active Trade Manager...")
    
    if not connect_mt5(ACCOUNT, PASSWORD, SERVER):
        return
        
    # --- SCHEDULE SCALP SCANNER ---
    # Scanning every 10 seconds for lightning fast M1 entries
    schedule.every(10).seconds.do(scalp_job)
    
    # --- WEEKLY NEWS SCHEDULE ---
    schedule.every().monday.at("19:29").do(news_job, symbol="XAUUSD")
    schedule.every().wednesday.at("23:29").do(news_job, symbol="EURUSD")
    
    print("Bot is running. Scalp scanner active. News schedule loaded.")
    
    try:
        while True:
            # 1. Run scheduled jobs (like the scanner or news)
            schedule.run_pending()
            
            # 2. Actively manage open trades EVERY SECOND
            manage_open_trades()
            
            # Sleep exactly 1 second so the active manager stays real-time
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("Bot stopped by user.")
    finally:
        shutdown_mt5()
        print("Disconnected from MT5.")

if __name__ == "__main__":
    main()
