from alpha_vantage.timeseries import TimeSeries
from alpha_vantage.techindicators import TechIndicators
import pandas as pd
import time
import os
import pickle
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from dotenv import load_dotenv

load_dotenv()  # reads variables from a .env file in the same folder

# ============================================
# CONFIG
# ============================================
API_KEY = os.getenv('ALPHA_VANTAGE_API_KEY')
SYMBOLS = ['AAPL', 'MSFT', 'GOOGL']  # <-- add/remove tickers here
CACHE_HOURS = 20  # cache expires after this many hours, forcing a fresh fetch

if not API_KEY:
    raise SystemExit("Missing ALPHA_VANTAGE_API_KEY — check your .env file.")

# Postgres connection — adjust to match your setup
DB_USER = 'postgres'
DB_PASSWORD = os.getenv('DB_PASSWORD')
DB_HOST = 'localhost'
DB_PORT = '5432'
DB_NAME = 'stocks_db'

if not DB_PASSWORD:
    raise SystemExit("Missing DB_PASSWORD — check your .env file.")

DB_URL = URL.create(
    drivername='postgresql+psycopg2',
    username=DB_USER,
    password=DB_PASSWORD,  # URL.create escapes special characters automatically
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME,
)
engine = create_engine(DB_URL)

ts = TimeSeries(key=API_KEY, output_format='pandas')
ti = TechIndicators(key=API_KEY, output_format='pandas')


# ============================================
# CACHED / SAFE API CALL HELPER
# ============================================
def get_cached(name, ticker, func, **kwargs):
    """Fetch from Alpha Vantage, cache to disk, and reuse the cache only
    while it's still fresh (CACHE_HOURS). Older cache triggers a refetch."""
    path = f'{name}_{ticker}.pkl'

    if os.path.exists(path):
        age = datetime.now() - datetime.fromtimestamp(os.path.getmtime(path))
        if age < timedelta(hours=CACHE_HOURS):
            print(f"Loaded {name} ({ticker}) from cache (age: {age})")
            return pickle.load(open(path, 'rb'))
        else:
            print(f"Cache expired for {name} ({ticker}) — refetching")

    print(f"Fetching {name} ({ticker}) from Alpha Vantage...")
    try:
        result, meta = func(**kwargs)
        pickle.dump((result, meta), open(path, 'wb'))
        return result, meta
    except ValueError as e:
        print(f"API error fetching {name} ({ticker}): {e}")
        return None, None
    finally:
        # Always sleep after an API call attempt (success OR failure) so the
        # next request doesn't fire too soon and trip the per-second limit.
        # Free tier: 25 requests/day, 1 request/second — 15s is a safe gap.
        time.sleep(15)


# ============================================
# SAVE A DATAFRAME TO POSTGRES
# ============================================
def save_to_postgres(symbol, table_name, df):
    """Write a DataFrame to Postgres, tagging rows with the symbol.
    Deletes any existing rows for this symbol first, so re-running the
    script never creates duplicate rows for the same symbol+date."""
    df_to_save = df.copy()
    df_to_save.insert(0, 'symbol', symbol)
    df_to_save.index.name = 'date'
    try:
        with engine.begin() as conn:
            # Only delete if the table already exists — avoids an error on first run
            table_exists = engine.dialect.has_table(conn, table_name)
            if table_exists:
                conn.exec_driver_sql(
                    f'DELETE FROM "{table_name}" WHERE symbol = %s', (symbol,)
                )
            df_to_save.to_sql(table_name, conn, if_exists='append', index=True)
        print(f"Saved {table_name} ({symbol}) to Postgres — {len(df_to_save)} rows")
    except Exception as e:
        print(f"DB error saving {table_name} ({symbol}): {e}")


# ============================================
# FETCH + SAVE FOR ONE SYMBOL
# ============================================
def fetch_and_save(symbol):
    print(f"\n=== {symbol} ===")
    data, _ = get_cached('daily', symbol, ts.get_daily, symbol=symbol, outputsize='compact')
    sma20, _ = get_cached('sma20', symbol, ti.get_sma, symbol=symbol, interval='daily', time_period=20, series_type='close')
    sma50, _ = get_cached('sma50', symbol, ti.get_sma, symbol=symbol, interval='daily', time_period=50, series_type='close')
    rsi, _ = get_cached('rsi', symbol, ti.get_rsi, symbol=symbol, interval='daily', time_period=14, series_type='close')
    macd, _ = get_cached('macd', symbol, ti.get_macd, symbol=symbol, interval='daily', series_type='close')
    bbands, _ = get_cached('bbands', symbol, ti.get_bbands, symbol=symbol, interval='daily', time_period=20, series_type='close')

    if data is None:
        print(f"Skipping {symbol} — could not load price data.")
        return

    # --- Clean & align ---
    data = data.sort_index()
    start = data.index.min()

    indicators = {'sma20': sma20, 'sma50': sma50, 'rsi': rsi, 'macd': macd, 'bbands': bbands}
    for name, df in indicators.items():
        if df is not None:
            df = df.sort_index()
            df = df[df.index >= start]
            indicators[name] = df

    sma20, sma50, rsi, macd, bbands = (
        indicators['sma20'], indicators['sma50'], indicators['rsi'],
        indicators['macd'], indicators['bbands']
    )

    # --- Save to Postgres ---
    save_to_postgres(symbol, 'daily_prices', data)
    if sma20 is not None:
        save_to_postgres(symbol, 'sma20', sma20)
    if sma50 is not None:
        save_to_postgres(symbol, 'sma50', sma50)
    if rsi is not None:
        save_to_postgres(symbol, 'rsi', rsi)
    if macd is not None:
        save_to_postgres(symbol, 'macd', macd)
    if bbands is not None:
        save_to_postgres(symbol, 'bbands', bbands)


# ============================================
# RUN FOR ALL SYMBOLS
# ============================================
if __name__ == '__main__':
    for sym in SYMBOLS:
        fetch_and_save(sym)

    print("\nDone. Check pgAdmin (stocks_db) to confirm the data landed.")