import psycopg2
from psycopg2 import pool 
import threading
import queue
import yfinance
import time
import random
import sys
import requests
import json

# Global Variables
yfinance_queue = queue.Queue()
max_threads = 5  # Renamed for clarity
current_active_threads = 0
thread_lock = threading.Lock()
db_pool = None

# 1. Initialize the Connection Pool safely
try:
    db_pool = psycopg2.pool.SimpleConnectionPool(
        1, 20,
        host="localhost",
        database="stock_data",
        user="postgres",
        password="1234"
    )
    print("Database connection pool created.")
except Exception as e:
    print(f"Critical Error: Could not create DB pool. {e}")
    sys.exit(1)

def init_db():
    """Creates the table if it doesn't exist."""
    conn = db_pool.getconn()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS main_table (
                stock_id SERIAL PRIMARY KEY,
                stock_ticker VARCHAR(10) UNIQUE NOT NULL,
                gross_margin REAL,
                roic REAL,
                current_ratio REAL,
                interest_coverage_ratio REAL,
                debt_to_ebitda REAL,
                pe REAL,
                peg REAL,
                fcf_yield REAL,
                beta REAL,
                market_cap REAL,
                industrykey VARCHAR(50),
                sectorkey VARCHAR(50),
                updated_at TIMESTAMP DEFAULT NOW()
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS ticker_to_cik (
                       stock_ticker VARCHAR(10) PRIMARY KEY,
                       cik VARCHAR(10) NOT NULL,
                       exchange VARCHAR(20) NOT NULL
                       )
        ''')
        conn.commit()
        print("Database initialized and table verified.")
    except Exception as e:
        print(f"Init DB failed: {e}")
    finally:
        db_pool.putconn(conn)

def yfinance_fetching(ticker_symbol): 
    global current_active_threads

    time.sleep(random.uniform(1, 3))
    conn = None
    try:
        conn = db_pool.getconn()
        cursor = conn.cursor()
        
        clean_ticker = ticker_symbol.strip()
        print(f"Processing: {clean_ticker}")
        
        ticker_obj = yfinance.Ticker(clean_ticker)
        
        # Safe Data Extraction
        info = ticker_obj.info
        income = ticker_obj.financials
        balance = ticker_obj.balance_sheet

        def safe_get(df, key):
            try:
                val = df.loc[key].iloc[0]
                return float(val) 
            except:
                return 0.0

        #Calc
        rev = safe_get(income, 'Total Revenue')
        cost_rev = safe_get(income, 'Cost Of Revenue')
        gross_margin = (rev - cost_rev) / rev if rev else 0.0

        op_income = safe_get(income, 'Operating Income')
        tax_prov = safe_get(income, 'Tax Provision')
        pretax = safe_get(income, 'Pretax Income')
        
        tax_rate = tax_prov / pretax if pretax else 0.0
        nopat = op_income * (1 - tax_rate)

        total_equity = safe_get(balance, 'Stockholders Equity')
        total_debt = safe_get(balance, 'Total Debt')
        cash = safe_get(balance, 'Cash And Cash Equivalents')
        
        invested_capital = total_equity + total_debt - cash
        roic = nopat / invested_capital if invested_capital else 0.0

        interest_exp = abs(safe_get(income, 'Interest Expense'))
        int_coverage = op_income / interest_exp if interest_exp else 0.0
        
        # Info Dict (Handle NoneTypes safely) 
        # We use 'or 0' to ensure we don't try to float(None)
        cur_ratio = info.get("currentRatio") or 0.0
        total_debt = info.get('totalDebt') or 0.0
        ebitda = info.get('ebitda') or 0.0

        if total_debt is not None and ebitda and ebitda != 0:
            debt_to_ebitda = total_debt / ebitda
        else:
            debt_to_ebitda = 0  # Or None, depending on your SQL preference
        pe_ratio = info.get("forwardPE") or info.get("trailingPE") or 0.0
        # Extract PEG ratio with a fallback and debug check
        raw_peg = info.get("trailingPegRatio") or info.get("pegRatio")

        if raw_peg is not None:
            peg_ratio = float(raw_peg)
            print("V")
        else:
            # If it's truly missing, we might want to store it as NULL in DB 
            # or 0.0 if your DB column doesn't allow NULLs
            peg_ratio = 0.0 
            
        beta = info.get("beta") or 0.0
        
        mkt_cap = info.get('marketCap') or 1.0
        fcf_yield = (info.get('freeCashflow') or 0.0) / mkt_cap

        industrykey = info.get("industryKey") or ""
        sectorkey = info.get("sectorKey") or ""

        print(mkt_cap,industrykey,sectorkey,beta)

        # Wrap everything in float() to kill the "numpy.float64" type
        final_dataset = (
            clean_ticker, 
            float(gross_margin), 
            float(roic), 
            float(cur_ratio), 
            float(int_coverage), 
            float(debt_to_ebitda), 
            float(pe_ratio), 
            float(peg_ratio), 
            float(fcf_yield),
            float(beta),
            float(mkt_cap),
            str(industrykey),
            str(sectorkey)
        )

        cursor.execute("""
            INSERT INTO main_table 
            (stock_ticker, gross_margin, roic, current_ratio, interest_coverage_ratio, debt_to_ebitda, pe, peg, fcf_yield,beta,market_cap,industrykey,sectorkey) 
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (stock_ticker) DO UPDATE SET 
                updated_at = NOW(),
                gross_margin = EXCLUDED.gross_margin,
                roic = EXCLUDED.roic,
                current_ratio = EXCLUDED.current_ratio,
                interest_coverage_ratio = EXCLUDED.interest_coverage_ratio,
                debt_to_ebitda = EXCLUDED.debt_to_ebitda,
                peg = EXCLUDED.peg,
                pe = EXCLUDED.pe,
                fcf_yield = EXCLUDED.fcf_yield,
                beta = EXCLUDED.beta,
                market_cap = EXCLUDED.market_cap;
        """, final_dataset)
        
        conn.commit()
        print(f"Finished: {clean_ticker}")

    except Exception as e:
        if "429" in str(e):
            print(f"Rate limited on {ticker_symbol}! Sleeping for 60s...")
            time.sleep(60) # Long sleep to let the IP cool down
            # Optional: put the ticker back in the queue to try again later
            yfinance_queue.put(ticker_symbol)
        else:
            print(f" Error on {ticker_symbol}: {e}")
        # Consider printing traceback if needed: import traceback; traceback.print_exc()

    finally:
        if conn:
            db_pool.putconn(conn)
        with thread_lock:
            current_active_threads -= 1

def start_scraping():
    global current_active_threads
    
    # Load tickers
    try:
        with open("Database_build/US_stock_tickers.txt", "r") as f:
            tickers = f.readlines()
    except FileNotFoundError:
        print("Error: Ticker file not found.")
        return

    # Fill Queue
    for t in tickers:
        if t.strip():
            yfinance_queue.put(t)

    print(f"Starting scrape for {yfinance_queue.qsize()} stocks...")

    # Main Loop: Only spawns if we are under the limit
    while not yfinance_queue.empty():
        
        # Check if we have "slots" open
        can_spawn = False
        with thread_lock:
            if current_active_threads < max_threads:
                current_active_threads += 1
                can_spawn = True
        
        if can_spawn:
            # Get next job and start thread
            ticker = yfinance_queue.get()
            t = threading.Thread(target=yfinance_fetching, args=(ticker,), daemon=True)
            t.start()
        else:
            # Wait a bit for a thread to finish before checking again
            time.sleep(0.5)

    # Wait for remaining threads to finish
    while current_active_threads > 0:
        print(f"Waiting for {current_active_threads} threads to finish...")
        time.sleep(1)

    print(" All tasks finished.")

def set_the_cik_to_ticker_table_from_edgar_gov():
    try:
        conn = db_pool.getconn()
        cursor = conn.cursor()
        with open("Database_build/company_tickers_exchange.json", "r") as file:
            data = json.load(file)
            data = data.get("data")

        for i in data:
            cursor.execute("""
            INSERT INTO ticker_to_cik 
            (stock_ticker,cik,exchange) 
            VALUES (%s, %s, %s)
        """, [i[2],i[0],i[3] or ""])

    except Exception as e:
        print(f"Failed due to : {e}")
    finally:
        conn.commit()
        db_pool.putconn(conn)

if __name__ == "__main__":
    #init_db()       # 1. Setup DB
    #set_the_cik_to_ticker_table_from_edgar_gov()
    #start_scraping() # 2. Start Process
    pass