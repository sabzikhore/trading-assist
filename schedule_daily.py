"""Automated Pre-Market Daily Scheduler for Swing Trading Assistant.

Can be run continuously via loop, or scheduled using:
1. Windows Task Scheduler:
   Action: Start a program
   Program: python.exe
   Arguments: e:/Trading Assist/main.py scan
   Trigger: Daily, Monday-Friday at 08:30 AM (before market open)

2. Linux / macOS Cron:
   30 8 * * 1-5 cd /path/to/project && /usr/bin/python3 main.py scan >> /path/to/project/cron.log 2>&1
"""

import argparse
import sys
import time
from datetime import datetime
from main import run_daily_scan, load_watchlist


def run_scheduler(target_time_str: str = "08:30"):
    print(f"[*] Pre-market scheduler initialized. Will execute daily at {target_time_str} Monday-Friday.")
    print("    Press Ctrl+C to terminate.")

    executed_today = False
    last_run_date = None

    while True:
        now = datetime.now()
        current_time_str = now.strftime("%H:%M")
        today_date = now.strftime("%Y-%m-%d")
        weekday = now.weekday()  # 0=Monday, 4=Friday, 5=Saturday, 6=Sunday

        # Check if it's a weekday and time matches
        if weekday < 5:
            if current_time_str == target_time_str and last_run_date != today_date:
                print(f"\n[!] Triggering daily scan for {today_date} at {current_time_str} ...")
                syms = load_watchlist()
                run_daily_scan(symbols=syms)
                last_run_date = today_date
                time.sleep(65)  # Avoid duplicate trigger in the same minute
        
        time.sleep(20)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Swing Assistant Daily Scheduler")
    parser.add_argument("--time", default="08:30", help="Time of day to run (HH:MM, default 08:30)")
    parser.add_argument("--once", action="store_true", help="Run once immediately and exit")
    args = parser.parse_args()

    if args.once:
        print("[*] Running single execution ...")
        syms = load_watchlist()
        run_daily_scan(symbols=syms)
    else:
        run_scheduler(args.time)
