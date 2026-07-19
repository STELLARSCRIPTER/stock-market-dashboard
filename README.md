# Stock Market Dashboard

An end-to-end data pipeline and interactive dashboard tracking AAPL, GOOGL, and MSFT built from a live financial API through to a published Power BI report.

## Preview

A full dashboard preview (PDF export) is included in this repo see `alpha_vantage_dashboard.pdf`.

## Pipeline Overview

**Alpha Vantage API → Python → PostgreSQL → Power BI**

1. **Data collection (`stock_analysis.py`)** — Pulls daily price data and technical indicators (SMA20, SMA50, RSI, Bollinger Bands) from the Alpha Vantage API for multiple stock tickers, with local caching to respect API rate limits.
2. **Storage (PostgreSQL)** — Cleaned data is written to a structured Postgres database, with each table tagged by symbol and date, and duplicate-safe writes on every re-run.
3. **Automation (`run_daily.bat` + Windows Task Scheduler)** — The script runs automatically once per day, refreshing the dataset with the latest trading data. Cache automatically expires after 20 hours so each run pulls fresh data.
4. **Visualization (Power BI)** — A two-page interactive dashboard:
   - **Trends** — price charts, SMA overlay, RSI trend, and a live RSI gauge, with slicers to filter by company and month.
   - **Comparison** — side-by-side comparison of latest price, % price change, trading volume, RSI, and SMA20 vs SMA50 across all three companies.

## Tech Stack

- **Python** — `alpha_vantage`, `pandas`, `sqlalchemy`, `psycopg2`, `python-dotenv`
- **PostgreSQL** — relational storage with composite-key relationships across 5 tables
- **Power BI** — data modeling (DAX measures), interactive visuals, dashboard design
- **Windows Task Scheduler** — daily automation
- **Git/GitHub** — version control with secrets excluded via `.gitignore`

## Key DAX Measures

- `Latest Close` — most recent closing price per symbol
- `Current RSI` — most recent RSI value per symbol
- `Price Change %` — percentage change from first to latest recorded price
- `Latest SMA20` / `Latest SMA50` — most recent moving averages

## Data Model

Five related tables (`daily_prices`, `sma20`, `sma50`, `rsi`, `bbands`) are joined on a composite key (`symbol` + `date`) with one-to-one relationships, since Power BI relationships support only a single join column.

## Notes

- Alpha Vantage's free tier is limited to 25 requests/day and 1 request/second — the script includes rate-limit-safe delays and local caching.
- The MACD indicator requires a paid Alpha Vantage plan and is gracefully skipped on the free tier.
