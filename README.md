# ePortfolio Manager

ePortfolio Manager is a comprehensive stock portfolio management application built with Python (FastAPI). It provides both a clean, responsive Web UI and a robust REST API to manage multiple stock portfolios, track performance, and visualize asset allocation.

## Features

*   **Portfolio Dashboard**: View a summary of all your portfolios with calculated Profit & Loss (PNL) metrics (Daily, Weekly, Monthly, Quarterly, Yearly, and Total).
*   **Performance Indicators**: Top portfolios display key metrics with tooltips:
    *   **Total Return**: Overall percentage gain/loss
    *   **CAGR**: Compound Annual Growth Rate
    *   **Sharpe Ratio**: Risk-adjusted returns
    *   **Beta**: Market correlation measure
    *   **Max Drawdown**: Largest peak-to-trough decline
*   **Live Market Data**: Real-time stock prices fetched via Yahoo Finance API.
    *   **Parallel Processing**: Uses ThreadPoolExecutor for fast price updates
    *   **Visual Indicators**: Current prices are color-coded (Green for profit, Red for loss) based on the buy price.
*   **Detailed Portfolio View**:
    *   **Visual Insights**: Interactive charts showing portfolio constituents (weightage) and sector allocation using Chart.js.
    *   **Performance Heatmaps**: Three color-coded heatmaps showing Daily (±5%), Weekly (±10%), and Monthly (±15%) stock performance.
    *   **Monthly PNL Summary**: Interactive tiles showing invested amount, daily/yearly/total PNL, backtest accuracy, and forecast predictions.
    *   **PNL Trend Chart**: Plotly.js chart displaying actual monthly changes, past 3-month predictions (backtest), and 3-month forecast.
    *   **PNL Table**: Comprehensive table showing past 9 months + current month + 3-month forecast with actual, backtest, and forecasted values.
    *   **Holdings Management**: View detailed stock lists with auto-calculated weightage and PNL.
    *   **Resizable Cards**: All dashboard cards can be resized by dragging.
    *   **Edit/Add Stocks**: Easily add new stocks or edit existing holdings via a modal interface.
    *   **Auto-Populate Stock Info**: Enter symbol and date to auto-fetch price, sector, and market cap from Yahoo Finance.
*   **Stock Details Page**: Click on any stock symbol to view comprehensive analysis:
    *   **PNL Tiles**: Day, Month, Year, Total PNL changes (% and value), plus 3-month forecast
    *   **Price Trend Chart**: Interactive Plotly chart showing stock price history with backtest and forecast
    *   **Monthly PNL Table**: Detailed breakdown of actual, predicted, and forecasted monthly changes
    *   **Fundamental Analysis**: P/E Ratio, EPS, Market Cap, Dividend Yield, 52-Week High/Low
    *   **Technical Analysis**: 20/50/200 Day SMAs, RSI, Volume, Support/Resistance levels
    *   **Related News**: Latest news with popup modal showing title, date, publisher, and link to full article
    *   **Expert Recommendations**: Analyst ratings with target prices and recommendation breakdown
*   **Portfolio Management**:
    *   **Create**: Create named portfolios with descriptions.
    *   **Delete**: Securely delete portfolios with a confirmation modal.
    *   **Bulk Import**: Import stocks directly from a CSV file during portfolio creation with validation and error reporting.
    *   **Manual Entry**: Add stocks one by one with auto-fetch capabilities.
*   **Theme Support**: Toggle between Dark and Light themes (Bootstrap 5.3 themes with localStorage persistence).
*   **Dual Interface**:
    *   **Web UI**: Server-side rendered HTML using Jinja2 and Bootstrap 5.
    *   **REST API**: Full JSON API for programmatic access and integration.

## Tech Stack

*   **Backend**: Python 3.10+, FastAPI, SQLAlchemy
*   **Database**: SQLite
*   **Frontend**: HTML5, Bootstrap 5.3, Jinja2 Templates
*   **Visualization**: Chart.js, Plotly.js
*   **Data Processing**: Pandas, Yfinance (Live Data), Curl_cffi (SSL Handling), python-dateutil
*   **Concurrency**: ThreadPoolExecutor for parallel data fetching

## Installation

1.  **Clone or Navigate to the project directory**:
    ```bash
    cd python-stock-portfolio-manager
    ```

2.  **Create a Virtual Environment** (Optional but recommended):
    ```bash
    python -m venv venv
    source venv/bin/activate  # On Windows: venv\Scripts\activate
    ```

3.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

## Running the Application

1.  **Start the Server**:
    ```bash
    python main.py
    ```
    Or using `uvicorn` directly for development:
    ```bash
    uvicorn main:app --reload
    ```

2.  **Access the Application**:
    *   **Web Interface**: Open [http://localhost:8000](http://localhost:8000) in your browser.
    *   **API Documentation**: Open [http://localhost:8000/docs](http://localhost:8000/docs) to explore the Swagger UI.

## CSV Import

### Overview

The application supports bulk importing stocks via CSV file when creating a new portfolio. The CSV import includes:
- **Client-side validation**: Preview and validate your CSV before upload
- **Server-side validation**: Detailed error messages for invalid rows
- **Partial import support**: Valid rows are imported even if some rows have errors

### CSV Format Requirements

| Column | Required | Description | Example |
|--------|----------|-------------|---------|
| `symbol` | Yes | Stock ticker symbol | `AAPL`, `RELIANCE.NS` |
| `buy_date` | Yes | Purchase date (YYYY-MM-DD) | `2024-01-15` |
| `price` | Yes | Buy price per share | `185.50` |
| `quantity` | Yes | Number of shares | `10` |
| `sector_industry` | Yes | Industry/Sector name | `Technology`, `Banks` |
| `marketcap` | Yes | Market cap category | `LARGECAP`, `MIDCAP`, `SMALLCAP` |

### Example CSV File

```csv
symbol,buy_date,price,quantity,sector_industry,marketcap
AAPL,2023-01-15,150.00,10,Technology,LARGECAP
MSFT,2023-02-20,250.00,15,Technology,LARGECAP
JPM,2023-03-10,135.50,20,Banks,LARGECAP
GOOGL,2023-04-05,105.25,25,Technology,LARGECAP
TSLA,2023-05-12,180.00,8,Auto,LARGECAP
```

### Example for Indian Stocks (NSE)

```csv
symbol,buy_date,price,quantity,sector_industry,marketcap
RELIANCE.NS,2024-01-15,2450.50,20,Petroleum,LARGECAP
INFY.NS,2024-02-10,1580.75,30,IT,LARGECAP
SBIN.NS,2024-03-05,625.00,50,Banks,LARGECAP
TATASTEEL.NS,2024-04-20,145.30,100,Iron and Steel,LARGECAP
CGPOWER.NS,2024-05-15,450.00,40,Electric Equipment,SMALLCAP
```

### Market Cap Values

The `marketcap` column accepts the following values:
- `LARGECAP` - Large cap stocks
- `MIDCAP` - Mid cap stocks  
- `SMALLCAP` - Small cap stocks

### Error Handling

If your CSV has errors, the application will:
1. Display an error alert on the portfolio creation page
2. Show detailed row-by-row error messages
3. Preserve your form data (name, description) so you can fix and retry

Common validation errors:
- Missing required columns
- Empty values in required fields
- Invalid date format (use YYYY-MM-DD)
- Invalid numeric values for price/quantity

## Project Structure

```
python-stock-portfolio-manager/
├── app/
│   ├── routers/            # API and Web route handlers
│   ├── static/             # CSS, JS, and images
│   ├── templates/          # Jinja2 HTML templates
│   ├── crud.py             # Database CRUD operations
│   ├── database.py         # Database connection setup
│   ├── models.py           # SQLAlchemy database models
│   └── schemas.py          # Pydantic models for validation
├── main.py                 # Application entry point
├── requirements.txt        # Project dependencies
└── README.md               # Project documentation
```

## Recent Updates

### Version 3.0 (December 2024)
- **Stock Details Page**: New comprehensive stock analysis page accessible by clicking stock symbols
  - PNL tiles for day/month/year/total changes with 3-month forecast
  - Interactive Plotly price chart with historical, backtest, and forecast data
  - Fundamental analysis card (P/E, EPS, Market Cap, Dividend Yield, 52W High/Low)
  - Technical analysis card (SMAs, RSI, Volume, Support/Resistance)
  - Related news with popup modal showing full details
  - Expert recommendations with analyst ratings
- **Multiple Performance Heatmaps**: Added Weekly and Monthly heatmaps alongside Daily
  - Daily: ±5% scale
  - Weekly: ±10% scale
  - Monthly: ±15% scale
- **Monthly PNL Summary**: New summary section in portfolio details
  - 6 interactive tiles (Invested, Daily PNL, Yearly PNL, Total PNL, Backtest, Forecast)
  - Plotly.js chart showing actual vs predicted vs forecasted monthly changes
  - Comprehensive table with 13 months of data (9 past + current + 3 forecast)
- **Currency Symbol Removal**: Cleaned up all currency symbols (₹, $, USD) for universal compatibility
- **News Popup Modal**: Clickable news titles now open a modal with full article details

### Version 2.0
- **Performance Optimization**: Parallel processing for stock price fetching using ThreadPoolExecutor
- **Auto-Populate Stock Info**: Automatically fetch price, sector, and market cap when adding stocks
- **Performance Indicators**: Dashboard now shows Total Return, CAGR, Sharpe Ratio, Beta, and Max Drawdown
- **Daily Heatmap**: Visual heatmap showing daily performance with color gradients
- **Resizable Cards**: All cards in portfolio details can be resized
- **Theme Switcher**: Dark/Light theme toggle with persistence
- **CSV Error Handling**: Comprehensive validation with detailed error messages
- **Theme-Aware UI**: Dashboard and tables adapt to selected theme

## License

This project is open source and available under the [MIT License](LICENSE).
