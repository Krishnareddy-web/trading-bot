import os
import time
import schedule
from dotenv import load_dotenv

from mt5_utils import connect_mt5, shutdown_mt5
from risk_manager import RiskManager
from strategy_smc import run_smc_strategy
from trade_manager import manage_open_trades

load_dotenv()

ACCOUNT = os.getenv("MT5_ACCOUNT")
PASSWORD = os.getenv("MT5_PASSWORD")
SERVER = os.getenv("MT5_SERVER")

risk_manager = RiskManager(daily_trade_limit=2, risk_usd=900.0, reward_usd=1800.0)

def smc_job():
    print("Scanning market for Institutional SMC Setups (4H/1H/5M)...")
    state = risk_manager.evaluate_trading_state()
    
    if state["day_locked"]:
        print(f"Day is locked: {state['reason']}. Skipping trade.")
        return
        
    run_smc_strategy()

def main():
    print("=========================================================")
    print("Starting Institutional SMC Order Block & S&D Scalper...")
    print("Risk Per Trade: $900 | Reward Per Trade: $1,800 (1:2 R:R)")
    print("Max Daily Trades: 2 (1 Win = Day Done)")
    print("=========================================================")
    
    if not connect_mt5(ACCOUNT, PASSWORD, SERVER):
        return
        
    # Schedule SMC scanner every 1 second for ultra-fast 1M sniper execution
    schedule.every(1).seconds.do(smc_job)
    
    print("Bot is active and listening for 100% rule-based sniper setups.")
    
    try:
        while True:
            # 1. Run scheduled strategy scans
            schedule.run_pending()
            
            # 2. Actively manage open trades (Move SL to Breakeven at +1R)
            manage_open_trades()
            
            # Sleep 1 second for smooth execution
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("Bot stopped by user.")
    finally:
        shutdown_mt5()
        print("Disconnected from MT5.")

if __name__ == "__main__":
    main()
