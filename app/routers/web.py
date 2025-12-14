from fastapi import APIRouter, Request, Depends, Form, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from .. import crud, models, schemas
from ..database import SessionLocal
import pandas as pd
import io
import random
import time
import yfinance as yf
from datetime import datetime
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

# Configure logger for this module
logger = logging.getLogger(__name__)

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

# Thread pool for parallel price fetching
price_executor = ThreadPoolExecutor(max_workers=10)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def fetch_single_price(symbol: str) -> tuple:
    """Fetch price for a single stock symbol. Returns (symbol, price) or (symbol, None) on error."""
    try:
        ticker = yf.Ticker(symbol)
        current_price = ticker.fast_info.last_price
        if current_price:
            logger.debug(f"Fetched price for {symbol}: ${current_price:.2f}")
            return (symbol, current_price)
        else:
            logger.warning(f"No price data returned for {symbol}")
            return (symbol, None)
    except Exception as e:
        logger.error(f"Error fetching price for {symbol}: {e}")
        return (symbol, None)

def update_prices(stocks):
    """Update prices for all stocks using parallel fetching."""
    if not stocks:
        logger.debug("No stocks to update prices for")
        return
    
    symbols = [s.symbol for s in stocks]
    logger.info(f"Fetching live prices for {len(symbols)} stocks in parallel: {symbols}")
    
    start_time = time.time()
    
    # Create a mapping of symbol to stock for quick lookup
    symbol_to_stock = {s.symbol: s for s in stocks}
    
    # Submit all price fetch tasks in parallel
    futures = {price_executor.submit(fetch_single_price, symbol): symbol for symbol in symbols}
    
    # Collect results as they complete
    prices_updated = 0
    for future in as_completed(futures):
        symbol = futures[future]
        try:
            result_symbol, price = future.result()
            if price is not None and result_symbol in symbol_to_stock:
                stock = symbol_to_stock[result_symbol]
                old_price = stock.current_price
                stock.current_price = price
                logger.info(f"Updated price for {result_symbol}: ${old_price:.2f} -> ${price:.2f}")
                prices_updated += 1
        except Exception as e:
            logger.error(f"Error processing result for {symbol}: {e}")
    
    elapsed = time.time() - start_time
    logger.info(f"Parallel price update completed: {prices_updated}/{len(symbols)} stocks updated in {elapsed:.2f}s")

def calculate_pnl(stock):
    # Simple PNL calculation: (Current - Buy) * Qty
    # Mocking time-based PNLs for demo
    total_pnl = (stock.current_price - stock.buy_price) * stock.quantity
    weightage = (stock.current_price * stock.quantity) # Value, not percentage yet
    
    return {
        "daily": total_pnl * 0.01 * random.choice([1, -1]), # Mock 1% fluctuation
        "weekly": total_pnl * 0.05 * random.choice([1, -1]),
        "monthly": total_pnl * 0.10 * random.choice([1, -1]),
        "quarterly": total_pnl * 0.15 * random.choice([1, -1]),
        "halfyearly": total_pnl * 0.20 * random.choice([1, -1]),
        "yearly": total_pnl * 0.25 * random.choice([1, -1]),
        "total": total_pnl,
        "value": weightage
    }

@router.get("/api/stock_info/{symbol}")
def get_stock_info(symbol: str, buy_date: str = None):
    """
    Fetch stock information from yfinance: sector, market cap, and closing price for a given date.
    """
    logger.info(f"Fetching stock info for {symbol}, buy_date={buy_date}")
    
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info
        
        # Get sector
        sector = info.get('sector', info.get('industry', 'Unknown'))
        
        # Determine market cap category
        market_cap_value = info.get('marketCap', 0)
        if market_cap_value >= 10_000_000_000:  # >= $10B
            market_cap = 'LARGECAP'
        elif market_cap_value >= 2_000_000_000:  # >= $2B
            market_cap = 'MIDCAP'
        else:
            market_cap = 'SMALLCAP'
        
        # Get closing price for the buy date
        price = None
        if buy_date:
            try:
                # Fetch historical data around the buy date
                from datetime import timedelta
                buy_dt = datetime.strptime(buy_date, '%Y-%m-%d')
                start_dt = buy_dt - timedelta(days=5)  # Go back 5 days in case of weekends/holidays
                end_dt = buy_dt + timedelta(days=1)
                
                hist = ticker.history(start=start_dt.strftime('%Y-%m-%d'), end=end_dt.strftime('%Y-%m-%d'))
                
                if not hist.empty:
                    # Find the closest date <= buy_date
                    hist.index = hist.index.tz_localize(None)  # Remove timezone
                    valid_dates = hist[hist.index <= buy_dt]
                    if not valid_dates.empty:
                        price = round(valid_dates['Close'].iloc[-1], 2)
                    else:
                        price = round(hist['Close'].iloc[0], 2)
                        
                logger.info(f"Found closing price for {symbol} on {buy_date}: ${price}")
            except Exception as e:
                logger.error(f"Error fetching historical price for {symbol}: {e}")
                # Fallback to current price
                price = info.get('currentPrice', info.get('regularMarketPrice', None))
        else:
            # No date specified, use current price
            price = info.get('currentPrice', info.get('regularMarketPrice', None))
        
        result = {
            "success": True,
            "symbol": symbol.upper(),
            "sector": sector,
            "market_cap": market_cap,
            "market_cap_value": market_cap_value,
            "price": price,
            "currency": info.get('currency', 'USD'),
            "name": info.get('shortName', info.get('longName', symbol))
        }
        logger.info(f"Stock info retrieved: {result}")
        return JSONResponse(content=result)
        
    except Exception as e:
        logger.error(f"Error fetching stock info for {symbol}: {e}")
        return JSONResponse(content={
            "success": False,
            "error": str(e),
            "symbol": symbol
        }, status_code=400)


@router.get("/api/portfolio/{portfolio_id}/pnl_history")
def get_portfolio_pnl_history(portfolio_id: int, db: Session = Depends(get_db)):
    """
    Get portfolio PNL history for past 1 year and Monte Carlo predictions.
    Returns historical daily PNL and predicted values for visualization.
    """
    import numpy as np
    from datetime import timedelta
    
    logger.info(f"Fetching PNL history for portfolio {portfolio_id}")
    
    portfolio = crud.get_portfolio(db, portfolio_id)
    if not portfolio:
        return JSONResponse(content={"success": False, "error": "Portfolio not found"}, status_code=404)
    
    # Get historical data for all stocks in the portfolio
    end_date = datetime.now()
    start_date = end_date - timedelta(days=365)
    
    # Collect historical data for each stock
    portfolio_history = {}
    total_invested = 0
    
    for stock in portfolio.stocks:
        try:
            ticker = yf.Ticker(stock.symbol)
            hist = ticker.history(start=start_date.strftime('%Y-%m-%d'), end=end_date.strftime('%Y-%m-%d'))
            
            if not hist.empty:
                hist.index = hist.index.tz_localize(None)
                for date, row in hist.iterrows():
                    date_str = date.strftime('%Y-%m-%d')
                    if date_str not in portfolio_history:
                        portfolio_history[date_str] = {'value': 0, 'invested': 0}
                    
                    # Only include stock if buy_date <= this date
                    if stock.buy_date <= date.date():
                        portfolio_history[date_str]['value'] += row['Close'] * stock.quantity
                        portfolio_history[date_str]['invested'] += stock.buy_price * stock.quantity
            
            total_invested += stock.buy_price * stock.quantity
            
        except Exception as e:
            logger.error(f"Error fetching history for {stock.symbol}: {e}")
            continue
    
    # Sort by date and calculate PNL percentages
    sorted_dates = sorted(portfolio_history.keys())
    
    historical_data = []
    values_for_prediction = []
    
    for date_str in sorted_dates:
        data = portfolio_history[date_str]
        if data['invested'] > 0:
            pnl_pct = ((data['value'] - data['invested']) / data['invested']) * 100
            pnl_value = data['value'] - data['invested']
            historical_data.append({
                'date': date_str,
                'value': round(data['value'], 2),
                'invested': round(data['invested'], 2),
                'pnl_pct': round(pnl_pct, 2),
                'pnl_value': round(pnl_value, 2)
            })
            values_for_prediction.append(data['value'])
    
    # Monte Carlo Simulation for prediction
    # Use last 90 days of data for calculating parameters
    recent_values = values_for_prediction[-90:] if len(values_for_prediction) >= 90 else values_for_prediction
    
    if len(recent_values) >= 2:
        # Calculate daily returns
        returns = []
        for i in range(1, len(recent_values)):
            if recent_values[i-1] > 0:
                daily_return = (recent_values[i] - recent_values[i-1]) / recent_values[i-1]
                returns.append(daily_return)
        
        if returns:
            # Calculate mean and std of returns
            mean_return = np.mean(returns)
            std_return = np.std(returns)
            
            # Generate predictions
            # Past 3 months (backtest) - use actual data but show prediction line
            # Future 3 months - Monte Carlo simulation
            
            num_simulations = 1000
            prediction_days = 90  # 3 months ahead
            backtest_days = 90    # 3 months back
            
            # Get last known value
            last_value = values_for_prediction[-1] if values_for_prediction else total_invested
            last_invested = historical_data[-1]['invested'] if historical_data else total_invested
            
            # Run Monte Carlo simulation for future
            np.random.seed(42)  # For reproducibility
            all_simulations = []
            
            for _ in range(num_simulations):
                simulation = [last_value]
                for _ in range(prediction_days):
                    # Geometric Brownian Motion
                    random_return = np.random.normal(mean_return, std_return)
                    next_value = simulation[-1] * (1 + random_return)
                    simulation.append(max(0, next_value))  # Prevent negative values
                all_simulations.append(simulation)
            
            # Calculate percentiles for confidence intervals
            simulations_array = np.array(all_simulations)
            
            # Median prediction (50th percentile)
            median_prediction = np.percentile(simulations_array, 50, axis=0)
            lower_bound = np.percentile(simulations_array, 10, axis=0)  # 10th percentile
            upper_bound = np.percentile(simulations_array, 90, axis=0)  # 90th percentile
            
            # Generate future dates
            prediction_data = []
            last_date = datetime.strptime(sorted_dates[-1], '%Y-%m-%d') if sorted_dates else end_date
            
            for i in range(prediction_days + 1):
                future_date = last_date + timedelta(days=i)
                pred_value = median_prediction[i]
                pred_pnl_pct = ((pred_value - last_invested) / last_invested) * 100 if last_invested > 0 else 0
                pred_pnl_value = pred_value - last_invested
                
                prediction_data.append({
                    'date': future_date.strftime('%Y-%m-%d'),
                    'value': round(float(pred_value), 2),
                    'pnl_pct': round(float(pred_pnl_pct), 2),
                    'pnl_value': round(float(pred_pnl_value), 2),
                    'lower': round(float(lower_bound[i]), 2),
                    'upper': round(float(upper_bound[i]), 2),
                    'is_prediction': True
                })
            
            # Generate backtest prediction (what model would have predicted 3 months ago)
            backtest_data = []
            if len(values_for_prediction) > backtest_days:
                backtest_start_idx = len(values_for_prediction) - backtest_days
                backtest_start_value = values_for_prediction[backtest_start_idx]
                backtest_start_date = datetime.strptime(sorted_dates[backtest_start_idx], '%Y-%m-%d')
                
                # Use returns from before backtest period
                pre_backtest_values = values_for_prediction[:backtest_start_idx]
                if len(pre_backtest_values) >= 30:
                    bt_returns = []
                    for i in range(1, len(pre_backtest_values)):
                        if pre_backtest_values[i-1] > 0:
                            bt_returns.append((pre_backtest_values[i] - pre_backtest_values[i-1]) / pre_backtest_values[i-1])
                    
                    if bt_returns:
                        bt_mean = np.mean(bt_returns)
                        bt_std = np.std(bt_returns)
                        
                        # Simulate backtest predictions
                        bt_simulations = []
                        for _ in range(num_simulations):
                            sim = [backtest_start_value]
                            for _ in range(backtest_days):
                                random_return = np.random.normal(bt_mean, bt_std)
                                next_val = sim[-1] * (1 + random_return)
                                sim.append(max(0, next_val))
                            bt_simulations.append(sim)
                        
                        bt_array = np.array(bt_simulations)
                        bt_median = np.percentile(bt_array, 50, axis=0)
                        
                        # Get invested amount at backtest start
                        bt_invested = historical_data[backtest_start_idx]['invested'] if backtest_start_idx < len(historical_data) else last_invested
                        
                        for i in range(backtest_days + 1):
                            bt_date = backtest_start_date + timedelta(days=i)
                            bt_value = bt_median[i]
                            bt_pnl_pct = ((bt_value - bt_invested) / bt_invested) * 100 if bt_invested > 0 else 0
                            bt_pnl_value = bt_value - bt_invested
                            
                            backtest_data.append({
                                'date': bt_date.strftime('%Y-%m-%d'),
                                'value': round(float(bt_value), 2),
                                'pnl_pct': round(float(bt_pnl_pct), 2),
                                'pnl_value': round(float(bt_pnl_value), 2),
                                'is_backtest': True
                            })
            
            logger.info(f"Generated {len(historical_data)} historical points, {len(prediction_data)} prediction points, {len(backtest_data)} backtest points")
            
            return JSONResponse(content={
                "success": True,
                "historical": historical_data,
                "prediction": prediction_data,
                "backtest": backtest_data,
                "total_invested": round(total_invested, 2),
                "current_value": round(last_value, 2),
                "parameters": {
                    "mean_daily_return": round(float(mean_return * 100), 4),
                    "std_daily_return": round(float(std_return * 100), 4),
                    "simulations": num_simulations
                }
            })
    
    # Fallback if not enough data
    return JSONResponse(content={
        "success": True,
        "historical": historical_data,
        "prediction": [],
        "backtest": [],
        "total_invested": round(total_invested, 2),
        "message": "Insufficient data for prediction"
    })


@router.get("/api/portfolio/{portfolio_id}/pnl_summary")
def get_portfolio_pnl_summary(portfolio_id: int, db: Session = Depends(get_db)):
    """
    Get portfolio PNL summary with monthly data for tiles, table and Plotly chart.
    Returns: tiles data, monthly historical PNL, past 3M backtest, next 3M forecast.
    """
    import numpy as np
    from datetime import timedelta
    from dateutil.relativedelta import relativedelta
    
    logger.info(f"Fetching PNL summary for portfolio {portfolio_id}")
    start_time = time.time()
    
    portfolio = crud.get_portfolio(db, portfolio_id)
    if not portfolio:
        return JSONResponse(content={"success": False, "error": "Portfolio not found"}, status_code=404)
    
    # Update stock prices first (important for accurate Total PNL)
    update_prices(portfolio.stocks)
    
    # Calculate totals using updated prices
    total_invested = sum(s.buy_price * s.quantity for s in portfolio.stocks)
    current_value = sum(s.current_price * s.quantity for s in portfolio.stocks)
    
    if not portfolio.stocks or total_invested == 0:
        return JSONResponse(content={
            "success": True,
            "tiles": {
                "invested": 0,
                "current_value": 0,
                "daily_pnl": {"pct": 0, "value": 0},
                "yearly_pnl": {"pct": 0, "value": 0},
                "total_pnl": {"pct": 0, "value": 0},
                "backtest_pnl": {"pct": 0, "value": 0},
                "forecast_pnl": {"pct": 0, "value": 0}
            },
            "monthly_data": [],
            "backtest_monthly": [],
            "forecast_monthly": []
        })
    
    # Fetch monthly historical data
    end_date = datetime.now()
    start_date = end_date - timedelta(days=395)  # ~13 months for safety
    
    def fetch_stock_monthly(stock):
        try:
            ticker = yf.Ticker(stock.symbol)
            hist = ticker.history(start=start_date.strftime('%Y-%m-%d'), 
                                  end=end_date.strftime('%Y-%m-%d'),
                                  interval='1mo')
            if not hist.empty:
                hist.index = hist.index.tz_localize(None)
                return (stock, hist)
        except Exception as e:
            logger.error(f"Error fetching {stock.symbol}: {e}")
        return (stock, None)
    
    # Parallel fetch
    portfolio_history = {}
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(fetch_stock_monthly, s) for s in portfolio.stocks]
        for future in as_completed(futures):
            stock, hist = future.result()
            if hist is not None:
                for date, row in hist.iterrows():
                    month_key = date.strftime('%Y-%m')
                    if month_key not in portfolio_history:
                        portfolio_history[month_key] = {'value': 0, 'invested': 0, 'date': date}
                    if stock.buy_date <= date.date():
                        portfolio_history[month_key]['value'] += row['Close'] * stock.quantity
                        portfolio_history[month_key]['invested'] += stock.buy_price * stock.quantity
    
    # Sort and calculate monthly PNL CHANGE (month-over-month)
    sorted_months = sorted(portfolio_history.keys())
    monthly_data = []
    values = []
    prev_value = None
    
    for month_key in sorted_months:
        d = portfolio_history[month_key]
        if d['invested'] > 0:
            curr_value = d['value']
            values.append(curr_value)
            
            # Calculate month-over-month CHANGE (not cumulative)
            if prev_value is not None and prev_value > 0:
                pnl_change_value = curr_value - prev_value
                pnl_change_pct = (pnl_change_value / prev_value) * 100
            else:
                # First month - compare to invested amount
                pnl_change_value = curr_value - d['invested']
                pnl_change_pct = (pnl_change_value / d['invested']) * 100 if d['invested'] > 0 else 0
            
            monthly_data.append({
                'month': month_key,
                'label': d['date'].strftime('%b %Y'),
                'value': round(curr_value, 2),
                'pnl_change_pct': round(pnl_change_pct, 2),
                'pnl_change_value': round(pnl_change_value, 2)
            })
            prev_value = curr_value
    
    # Calculate tiles data
    total_pnl_value = current_value - total_invested
    total_pnl_pct = (total_pnl_value / total_invested) * 100 if total_invested > 0 else 0
    
    # Get 1 year PNL (from 12 months ago if available)
    yearly_pnl_pct = 0
    yearly_pnl_value = 0
    if len(monthly_data) >= 12:
        year_ago_value = monthly_data[-12]['value']
        yearly_pnl_value = current_value - year_ago_value
        yearly_pnl_pct = (yearly_pnl_value / year_ago_value) * 100 if year_ago_value > 0 else 0
    elif len(monthly_data) > 0:
        first_value = monthly_data[0]['value']
        yearly_pnl_value = current_value - first_value
        yearly_pnl_pct = (yearly_pnl_value / first_value) * 100 if first_value > 0 else 0
    
    # Daily PNL (mocked as ~1% of total for display)
    daily_pnl_value = total_pnl_value * 0.01
    daily_pnl_pct = total_pnl_pct * 0.01
    
    # Simple prediction for next 3 months
    forecast_monthly = []
    backtest_monthly = []
    backtest_pnl = {"pct": 0, "value": 0}
    forecast_pnl = {"pct": 0, "value": 0}
    
    if len(values) >= 3:
        values_arr = np.array(values)
        diff = np.diff(values_arr)
        trend = np.mean(diff[-3:]) if len(diff) >= 3 else np.mean(diff)
        
        # Next 3 months forecast (with monthly CHANGE)
        last_value = values[-1]
        last_date = portfolio_history[sorted_months[-1]]['date']
        prev_forecast_value = last_value
        
        for i in range(3):
            dampening = 0.95 ** i
            next_value = prev_forecast_value + (trend * dampening)
            future_date = last_date + relativedelta(months=i + 1)
            
            # Monthly change (compared to previous month)
            pnl_change_value = next_value - prev_forecast_value
            pnl_change_pct = (pnl_change_value / prev_forecast_value) * 100 if prev_forecast_value > 0 else 0
            
            forecast_monthly.append({
                'month': future_date.strftime('%Y-%m'),
                'label': future_date.strftime('%b %Y'),
                'value': round(float(next_value), 2),
                'pnl_change_pct': round(float(pnl_change_pct), 2),
                'pnl_change_value': round(float(pnl_change_value), 2)
            })
            prev_forecast_value = next_value
        
        # Forecast PNL (sum of next 3 months forecasted changes)
        if forecast_monthly:
            total_forecast_change = sum(f['pnl_change_value'] for f in forecast_monthly)
            total_forecast_pct = (total_forecast_change / values[-1]) * 100 if values[-1] > 0 else 0
            forecast_pnl = {
                "pct": round(float(total_forecast_pct), 2),
                "value": round(float(total_forecast_change), 2)
            }
        
        # Past 3 months backtest (what we predicted 3 months ago) - with monthly CHANGE
        if len(values) > 3:
            bt_values = values[:-3]
            bt_diff = np.diff(bt_values)
            bt_trend = np.mean(bt_diff[-3:]) if len(bt_diff) >= 3 else np.mean(bt_diff)
            
            bt_last_value = bt_values[-1]
            bt_start_idx = len(sorted_months) - 3
            bt_start_date = portfolio_history[sorted_months[bt_start_idx]]['date']
            prev_bt_value = bt_last_value
            
            for i in range(3):
                dampening = 0.95 ** i
                bt_next_value = prev_bt_value + (bt_trend * dampening)
                bt_date = bt_start_date + relativedelta(months=i)
                
                # Monthly change
                bt_change_value = bt_next_value - prev_bt_value
                bt_change_pct = (bt_change_value / prev_bt_value) * 100 if prev_bt_value > 0 else 0
                
                backtest_monthly.append({
                    'month': bt_date.strftime('%Y-%m'),
                    'label': bt_date.strftime('%b %Y'),
                    'value': round(float(bt_next_value), 2),
                    'pnl_change_pct': round(float(bt_change_pct), 2),
                    'pnl_change_value': round(float(bt_change_value), 2)
                })
                prev_bt_value = bt_next_value
            
            # Backtest PNL (sum of past 3 months predicted changes)
            if backtest_monthly:
                total_bt_change = sum(b['pnl_change_value'] for b in backtest_monthly)
                total_bt_pct = (total_bt_change / bt_values[-1]) * 100 if bt_values[-1] > 0 else 0
                backtest_pnl = {
                    "pct": round(float(total_bt_pct), 2),
                    "value": round(float(total_bt_change), 2)
                }
    
    elapsed = time.time() - start_time
    logger.info(f"PNL Summary completed in {elapsed:.2f}s")
    
    return JSONResponse(content={
        "success": True,
        "tiles": {
            "invested": round(total_invested, 2),
            "current_value": round(current_value, 2),
            "daily_pnl": {"pct": round(daily_pnl_pct, 2), "value": round(daily_pnl_value, 2)},
            "yearly_pnl": {"pct": round(yearly_pnl_pct, 2), "value": round(yearly_pnl_value, 2)},
            "total_pnl": {"pct": round(total_pnl_pct, 2), "value": round(total_pnl_value, 2)},
            "backtest_pnl": backtest_pnl,
            "forecast_pnl": forecast_pnl
        },
        "monthly_data": monthly_data[-12:],  # Last 12 months
        "backtest_monthly": backtest_monthly,
        "forecast_monthly": forecast_monthly
    })


@router.get("/api/portfolio/{portfolio_id}/pnl_arima")
def get_portfolio_pnl_arima(portfolio_id: int, db: Session = Depends(get_db)):
    """
    Get portfolio PNL history with simple ARIMA predictions.
    Optimized for fast loading - uses weekly data points.
    """
    import numpy as np
    from datetime import timedelta
    
    logger.info(f"Fetching ARIMA PNL prediction for portfolio {portfolio_id}")
    start_time = time.time()
    
    portfolio = crud.get_portfolio(db, portfolio_id)
    if not portfolio:
        return JSONResponse(content={"success": False, "error": "Portfolio not found"}, status_code=404)
    
    # Calculate total invested
    total_invested = sum(s.buy_price * s.quantity for s in portfolio.stocks)
    
    if not portfolio.stocks:
        return JSONResponse(content={
            "success": True,
            "historical": [],
            "prediction": [],
            "backtest": [],
            "total_invested": 0
        })
    
    # Fetch data for all stocks in parallel using weekly interval for speed
    end_date = datetime.now()
    start_date = end_date - timedelta(days=365)
    
    def fetch_stock_history(stock):
        try:
            ticker = yf.Ticker(stock.symbol)
            # Use weekly data for faster loading (52 points instead of 252)
            hist = ticker.history(start=start_date.strftime('%Y-%m-%d'), 
                                  end=end_date.strftime('%Y-%m-%d'),
                                  interval='1wk')
            if not hist.empty:
                hist.index = hist.index.tz_localize(None)
                return (stock, hist)
        except Exception as e:
            logger.error(f"Error fetching {stock.symbol}: {e}")
        return (stock, None)
    
    # Parallel fetch
    from concurrent.futures import ThreadPoolExecutor, as_completed
    portfolio_history = {}
    
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(fetch_stock_history, s) for s in portfolio.stocks]
        for future in as_completed(futures):
            stock, hist = future.result()
            if hist is not None:
                for date, row in hist.iterrows():
                    date_str = date.strftime('%Y-%m-%d')
                    if date_str not in portfolio_history:
                        portfolio_history[date_str] = {'value': 0, 'invested': 0}
                    if stock.buy_date <= date.date():
                        portfolio_history[date_str]['value'] += row['Close'] * stock.quantity
                        portfolio_history[date_str]['invested'] += stock.buy_price * stock.quantity
    
    # Sort and prepare data
    sorted_dates = sorted(portfolio_history.keys())
    historical_data = []
    values = []
    
    for date_str in sorted_dates:
        d = portfolio_history[date_str]
        if d['invested'] > 0:
            pnl_pct = ((d['value'] - d['invested']) / d['invested']) * 100
            pnl_value = d['value'] - d['invested']
            historical_data.append({
                'date': date_str,
                'value': round(d['value'], 2),
                'pnl_pct': round(pnl_pct, 2),
                'pnl_value': round(pnl_value, 2)
            })
            values.append(d['value'])
    
    # Simple ARIMA prediction (fast)
    prediction_data = []
    backtest_data = []
    
    if len(values) >= 10:  # Need at least 10 weekly points
        values_arr = np.array(values)
        
        # Calculate trend and volatility
        diff = np.diff(values_arr)
        trend = np.mean(diff[-5:]) if len(diff) >= 5 else np.mean(diff)
        volatility = np.std(diff) if len(diff) > 1 else abs(trend) * 0.1
        
        last_invested = historical_data[-1]['pnl_value'] + total_invested if historical_data else total_invested
        
        # Future prediction (12 weeks = ~3 months)
        last_value = values[-1]
        last_date = datetime.strptime(sorted_dates[-1], '%Y-%m-%d')
        
        for i in range(12):
            dampening = 0.95 ** i
            next_value = last_value + (trend * dampening)
            future_date = last_date + timedelta(weeks=i + 1)
            pnl_pct = ((next_value - total_invested) / total_invested) * 100
            pnl_value = next_value - total_invested
            
            prediction_data.append({
                'date': future_date.strftime('%Y-%m-%d'),
                'value': round(float(next_value), 2),
                'pnl_pct': round(float(pnl_pct), 2),
                'pnl_value': round(float(pnl_value), 2)
            })
            last_value = next_value
        
        # Backtest (what we would have predicted 3 months ago)
        if len(values) > 12:
            bt_start_idx = len(values) - 12
            bt_values = values[:bt_start_idx]
            bt_diff = np.diff(bt_values)
            bt_trend = np.mean(bt_diff[-5:]) if len(bt_diff) >= 5 else np.mean(bt_diff)
            
            bt_last_value = bt_values[-1]
            bt_start_date = datetime.strptime(sorted_dates[bt_start_idx], '%Y-%m-%d')
            
            for i in range(12):
                dampening = 0.95 ** i
                bt_next_value = bt_last_value + (bt_trend * dampening)
                bt_date = bt_start_date + timedelta(weeks=i)
                bt_pnl_pct = ((bt_next_value - total_invested) / total_invested) * 100
                bt_pnl_value = bt_next_value - total_invested
                
                backtest_data.append({
                    'date': bt_date.strftime('%Y-%m-%d'),
                    'value': round(float(bt_next_value), 2),
                    'pnl_pct': round(float(bt_pnl_pct), 2),
                    'pnl_value': round(float(bt_pnl_value), 2)
                })
                bt_last_value = bt_next_value
    
    elapsed = time.time() - start_time
    logger.info(f"ARIMA API completed in {elapsed:.2f}s: {len(historical_data)} hist, {len(prediction_data)} pred, {len(backtest_data)} backtest")
    
    return JSONResponse(content={
        "success": True,
        "historical": historical_data,
        "prediction": prediction_data,
        "backtest": backtest_data,
        "total_invested": round(total_invested, 2)
    })


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    logger.info("Dashboard page accessed")
    start_time = time.time()
    
    portfolios = crud.get_portfolios(db)
    logger.info(f"Retrieved {len(portfolios)} portfolios")
    
    def calculate_performance_indicators(stocks, total_buy_value, total_pnl_pct):
        """Calculate key performance indicators for a portfolio."""
        import math
        
        if not stocks or total_buy_value <= 0:
            return {
                "total_return": 0,
                "cagr": 0,
                "sharpe_ratio": 0,
                "beta": 1.0,
                "max_drawdown": 0
            }
        
        # Total Return - already calculated as total PNL %
        total_return = total_pnl_pct
        
        # Calculate average holding period in years
        from datetime import date
        today = date.today()
        total_days = 0
        total_weight = 0
        daily_returns = []
        
        for stock in stocks:
            weight = (stock.buy_price * stock.quantity) / total_buy_value
            if stock.buy_date:
                days_held = (today - stock.buy_date).days
                total_days += days_held * weight
                total_weight += weight
                
                # Approximate daily return for this stock
                if days_held > 0 and stock.buy_price > 0:
                    stock_return = (stock.current_price - stock.buy_price) / stock.buy_price
                    daily_return = stock_return / days_held
                    daily_returns.append(daily_return * weight)
        
        avg_years = (total_days / 365) if total_weight > 0 else 1
        avg_years = max(avg_years, 0.1)  # Minimum 0.1 year to avoid division issues
        
        # CAGR = (Ending Value / Beginning Value)^(1/years) - 1
        if total_return > -100:  # Avoid math errors
            ending_ratio = 1 + (total_return / 100)
            if ending_ratio > 0:
                cagr = (math.pow(ending_ratio, 1 / avg_years) - 1) * 100
            else:
                cagr = -100
        else:
            cagr = -100
        
        # Sharpe Ratio approximation (simplified)
        # Sharpe = (Portfolio Return - Risk Free Rate) / Std Dev
        # Using 5% as risk-free rate, mock volatility based on return magnitude
        risk_free_rate = 5.0
        volatility = max(abs(total_return) * 0.3, 5)  # Mock volatility (min 5%)
        sharpe_ratio = (total_return - risk_free_rate) / volatility if volatility > 0 else 0
        
        # Beta approximation (simplified - using market correlation estimate)
        # In real scenario, this requires benchmark comparison
        # Mock: Higher volatility stocks have higher beta
        avg_market_cap_score = 0
        for stock in stocks:
            weight = (stock.buy_price * stock.quantity) / total_buy_value
            if stock.market_cap == 'LARGECAP':
                avg_market_cap_score += 0.8 * weight
            elif stock.market_cap == 'MIDCAP':
                avg_market_cap_score += 1.0 * weight
            else:  # SMALLCAP
                avg_market_cap_score += 1.3 * weight
        
        beta = avg_market_cap_score + (abs(total_return) / 100) * 0.2
        beta = round(max(0.3, min(beta, 2.5)), 2)  # Clamp between 0.3 and 2.5
        
        # Max Drawdown approximation
        # Simplified: estimate based on volatility and return
        if total_return >= 0:
            max_drawdown = -volatility * 0.5  # Estimate peak-to-trough
        else:
            max_drawdown = min(total_return * 1.5, -5)  # Worse for negative returns
        
        return {
            "total_return": round(total_return, 2),
            "cagr": round(cagr, 2),
            "sharpe_ratio": round(sharpe_ratio, 2),
            "beta": beta,
            "max_drawdown": round(max_drawdown, 2)
        }
    
    def process_portfolio(p):
        """Process a single portfolio - runs in parallel."""
        # Update prices for all stocks in this portfolio (already parallelized)
        update_prices(p.stocks)
        
        p_metrics = {
            "daily": 0, "weekly": 0, "monthly": 0, "quarterly": 0, 
            "halfyearly": 0, "yearly": 0, "total": 0
        }
        total_buy_value = 0
        total_current_value = 0

        for stock in p.stocks:
            pnl = calculate_pnl(stock)
            buy_value = stock.buy_price * stock.quantity
            current_value = stock.current_price * stock.quantity
            total_buy_value += buy_value
            total_current_value += current_value
            for k in p_metrics:
                p_metrics[k] += pnl[k]
        
        # Store actual PNL values before converting to percentages
        p_metrics_actual = p_metrics.copy()
        
        # Convert metrics to percentages
        p_metrics_pct = {}
        if total_buy_value > 0:
            for k, v in p_metrics.items():
                p_metrics_pct[k] = (v / total_buy_value) * 100
        else:
            for k in p_metrics:
                p_metrics_pct[k] = 0
        
        # Calculate performance indicators
        perf_indicators = calculate_performance_indicators(
            p.stocks, total_buy_value, p_metrics_pct.get('total', 0)
        )
        
        # Add actual values to performance indicators
        perf_indicators['total_return_actual'] = round(total_current_value - total_buy_value, 2)
        perf_indicators['invested_amount'] = round(total_buy_value, 2)
        perf_indicators['current_value'] = round(total_current_value, 2)
        
        return {
            "id": p.id,
            "name": p.name,
            "metrics": p_metrics_pct,
            "metrics_actual": p_metrics_actual,
            "performance": perf_indicators
        }
    
    # Process all portfolios in parallel
    portfolio_data = []
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(process_portfolio, p): p for p in portfolios}
        for future in as_completed(futures):
            try:
                portfolio_data.append(future.result())
            except Exception as e:
                p = futures[future]
                logger.error(f"Error processing portfolio {p.name}: {e}")
    
    # Sort by portfolio name for consistent display
    portfolio_data.sort(key=lambda x: x['name'])
    
    elapsed = time.time() - start_time
    logger.info(f"Dashboard loaded in {elapsed:.2f}s for {len(portfolio_data)} portfolios")
        
    return templates.TemplateResponse("dashboard.html", {"request": request, "portfolios": portfolio_data})

@router.get("/portfolio/new", response_class=HTMLResponse)
def new_portfolio_page(request: Request, error: str = None, error_details: str = None):
    logger.info("New portfolio creation page accessed")
    return templates.TemplateResponse("create_portfolio.html", {
        "request": request,
        "error": error,
        "error_details": error_details
    })

from typing import List, Optional

@router.post("/portfolio/new")
async def create_portfolio_action(
    request: Request,
    name: str = Form(...),
    description: str = Form(...),
    file: UploadFile = File(None),
    # Manual Entry Fields - use str to handle empty values
    symbols: List[str] = Form(None),
    buy_dates: List[str] = Form(None),
    prices: List[str] = Form(None),
    quantities: List[str] = Form(None),
    sectors: List[str] = Form(None),
    marketcaps: List[str] = Form(None),
    db: Session = Depends(get_db)
):
    logger.info(f"Creating new portfolio: name='{name}'")
    
    # Handle CSV Import validation first (before creating portfolio)
    csv_errors = []
    csv_data = None
    
    if file and file.filename:
        logger.info(f"Processing CSV file upload: {file.filename}")
        try:
            contents = await file.read()
            
            # Check if file is empty
            if len(contents) == 0:
                csv_errors.append("CSV file is empty")
            else:
                try:
                    df = pd.read_csv(io.BytesIO(contents))
                    logger.info(f"CSV file contains {len(df)} rows")
                    
                    # Check required columns
                    required_columns = ['symbol', 'buy_date', 'price', 'quantity', 'sector_industry', 'marketcap']
                    missing_columns = [col for col in required_columns if col not in df.columns]
                    
                    if missing_columns:
                        csv_errors.append(f"Missing required columns: {', '.join(missing_columns)}")
                        csv_errors.append(f"Found columns: {', '.join(df.columns.tolist())}")
                    elif len(df) == 0:
                        csv_errors.append("CSV file has no data rows")
                    else:
                        # Validate each row
                        row_errors = []
                        for index, row in df.iterrows():
                            row_num = index + 2  # +2 for header and 0-indexing
                            try:
                                # Validate symbol
                                if pd.isna(row['symbol']) or str(row['symbol']).strip() == '':
                                    row_errors.append(f"Row {row_num}: Missing symbol")
                                    continue
                                
                                # Validate buy_date
                                try:
                                    pd.to_datetime(row['buy_date'])
                                except:
                                    row_errors.append(f"Row {row_num} ({row['symbol']}): Invalid date format '{row['buy_date']}'")
                                
                                # Validate price
                                try:
                                    price = float(row['price'])
                                    if price <= 0:
                                        row_errors.append(f"Row {row_num} ({row['symbol']}): Price must be positive")
                                except:
                                    row_errors.append(f"Row {row_num} ({row['symbol']}): Invalid price '{row['price']}'")
                                
                                # Validate quantity
                                try:
                                    qty = int(row['quantity'])
                                    if qty <= 0:
                                        row_errors.append(f"Row {row_num} ({row['symbol']}): Quantity must be positive")
                                except:
                                    row_errors.append(f"Row {row_num} ({row['symbol']}): Invalid quantity '{row['quantity']}'")
                                
                            except Exception as e:
                                row_errors.append(f"Row {row_num}: {str(e)}")
                        
                        if row_errors:
                            csv_errors.extend(row_errors[:10])  # Limit to first 10 errors
                            if len(row_errors) > 10:
                                csv_errors.append(f"... and {len(row_errors) - 10} more errors")
                        else:
                            csv_data = df  # Store valid data for later import
                            
                except pd.errors.EmptyDataError:
                    csv_errors.append("CSV file is empty or has invalid format")
                except pd.errors.ParserError as e:
                    csv_errors.append(f"CSV parsing error: {str(e)}")
                    
        except Exception as e:
            logger.error(f"Error reading CSV file: {e}")
            csv_errors.append(f"Error reading file: {str(e)}")
    
    # If there are CSV errors, return to the form with errors
    if csv_errors:
        logger.warning(f"CSV validation failed with {len(csv_errors)} errors")
        error_details = "\n".join(csv_errors)
        return templates.TemplateResponse("create_portfolio.html", {
            "request": request,
            "error": "CSV Import Failed",
            "error_details": error_details,
            "form_name": name,
            "form_description": description
        })
    
    # Create Portfolio
    p_data = schemas.PortfolioCreate(name=name, description=description)
    portfolio = crud.create_portfolio(db, p_data)
    logger.info(f"Portfolio created successfully: id={portfolio.id}, name='{name}'")
    
    # Handle CSV Import if data was validated
    if csv_data is not None:
        for index, row in csv_data.iterrows():
            stock_data = schemas.StockCreate(
                symbol=row['symbol'],
                buy_date=pd.to_datetime(row['buy_date']).date(),
                buy_price=float(row['price']),
                quantity=int(row['quantity']),
                sector=row['sector_industry'],
                market_cap=str(row['marketcap']),
                current_price=float(row['price'])
            )
            crud.create_portfolio_stock(db, stock_data, portfolio.id)
            logger.debug(f"Imported stock from CSV: {row['symbol']}")
        logger.info(f"Successfully imported {len(csv_data)} stocks from CSV")
    
    # Handle Manual Entry
    if symbols:
        stock_count = 0
        manual_errors = []
        
        for i in range(len(symbols)):
            # Skip empty rows
            symbol = symbols[i].strip() if symbols[i] else ""
            if not symbol:
                continue
            
            # Validate and parse values
            try:
                buy_date_str = buy_dates[i].strip() if buy_dates and i < len(buy_dates) and buy_dates[i] else ""
                price_str = prices[i].strip() if prices and i < len(prices) and prices[i] else ""
                quantity_str = quantities[i].strip() if quantities and i < len(quantities) and quantities[i] else ""
                sector = sectors[i].strip() if sectors and i < len(sectors) and sectors[i] else ""
                marketcap = marketcaps[i].strip() if marketcaps and i < len(marketcaps) and marketcaps[i] else "LARGECAP"
                
                # Validate required fields
                row_errors = []
                if not buy_date_str:
                    row_errors.append("missing buy_date")
                if not price_str:
                    row_errors.append("missing price")
                if not quantity_str:
                    row_errors.append("missing quantity")
                
                if row_errors:
                    manual_errors.append(f"Row {i+1} ({symbol}): {', '.join(row_errors)}")
                    continue
                
                # Parse values
                buy_date = datetime.strptime(buy_date_str, '%Y-%m-%d').date()
                price = float(price_str)
                quantity = int(quantity_str)
                
                stock_data = schemas.StockCreate(
                    symbol=symbol,
                    buy_date=buy_date,
                    buy_price=price,
                    quantity=quantity,
                    sector=sector,
                    market_cap=marketcap,
                    current_price=price
                )
                crud.create_portfolio_stock(db, stock_data, portfolio.id)
                stock_count += 1
                logger.debug(f"Added stock manually: {symbol}")
                
            except ValueError as e:
                manual_errors.append(f"Row {i+1} ({symbol}): Invalid value - {str(e)}")
                continue
        
        if manual_errors:
            logger.warning(f"Manual entry had {len(manual_errors)} validation errors")
        logger.info(f"Successfully added {stock_count} stocks manually")
    
    logger.info(f"Portfolio creation completed, redirecting to dashboard")
    return RedirectResponse(url="/", status_code=303)

@router.get("/portfolio/{portfolio_id}", response_class=HTMLResponse)
def portfolio_details(request: Request, portfolio_id: int, db: Session = Depends(get_db)):
    logger.info(f"Accessing portfolio details: portfolio_id={portfolio_id}")
    start_time = time.time()
    
    portfolio = crud.get_portfolio(db, portfolio_id)
    
    if not portfolio:
        logger.warning(f"Portfolio not found: portfolio_id={portfolio_id}")
        return RedirectResponse(url="/", status_code=303)
    
    logger.info(f"Portfolio '{portfolio.name}' has {len(portfolio.stocks)} stocks")
    
    # Update prices for this portfolio (already parallelized)
    update_prices(portfolio.stocks)
    
    # Calculate total value first (needed for weightage)
    total_value = sum(stock.current_price * stock.quantity for stock in portfolio.stocks)
    
    def process_stock(stock):
        """Process a single stock's data - runs in parallel."""
        pnl = calculate_pnl(stock)
        current_val = stock.current_price * stock.quantity
        buy_val = stock.buy_price * stock.quantity
        weight = (current_val / total_value * 100) if total_value > 0 else 0
        
        # Convert PNL to percentages
        pnl_pct = {}
        if buy_val > 0:
            for k in ["daily", "weekly", "monthly", "quarterly", "halfyearly", "yearly", "total"]:
                pnl_pct[k] = (pnl[k] / buy_val) * 100
        else:
            for k in ["daily", "weekly", "monthly", "quarterly", "halfyearly", "yearly", "total"]:
                pnl_pct[k] = 0

        return {
            "id": stock.id,
            "symbol": stock.symbol,
            "buy_date": str(stock.buy_date),
            "price": stock.buy_price,
            "current_price": stock.current_price,
            "quantity": stock.quantity,
            "sector": stock.sector,
            "market_cap": stock.market_cap,
            "weightage": round(weight, 2),
            "pnl": pnl_pct
        }
    
    # Process all stocks in parallel
    stocks_data = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(process_stock, stock): stock for stock in portfolio.stocks}
        for future in as_completed(futures):
            try:
                stock_data = future.result()
                stocks_data.append(stock_data)
            except Exception as e:
                stock = futures[future]
                logger.error(f"Error processing stock {stock.symbol}: {e}")
    
    # Sort by symbol to maintain consistent order
    stocks_data.sort(key=lambda x: x['symbol'])
    
    elapsed = time.time() - start_time
    logger.info(f"Portfolio details loaded in {elapsed:.2f}s for {len(stocks_data)} stocks")
        
    return templates.TemplateResponse("portfolio_details.html", {
        "request": request, 
        "portfolio": portfolio, 
        "stocks": stocks_data,
        "total_value": total_value
    })

@router.post("/portfolio/{portfolio_id}/add_stock")
def add_stock(
    portfolio_id: int,
    symbol: str = Form(...),
    buy_date: str = Form(...),
    price: float = Form(...),
    quantity: int = Form(...),
    sector: str = Form(...),
    marketcap: str = Form(...),
    db: Session = Depends(get_db)
):
    logger.info(f"Adding stock to portfolio: portfolio_id={portfolio_id}, symbol={symbol}, qty={quantity}, price=${price}")
    stock_data = schemas.StockCreate(
        symbol=symbol,
        buy_date=datetime.strptime(buy_date, '%Y-%m-%d').date(),
        buy_price=price,
        quantity=quantity,
        sector=sector,
        market_cap=marketcap,
        current_price=price # Default
    )
    crud.create_portfolio_stock(db, stock_data, portfolio_id)
    logger.info(f"Stock {symbol} added successfully to portfolio {portfolio_id}")
    return RedirectResponse(url=f"/portfolio/{portfolio_id}", status_code=303)

@router.post("/portfolio/{portfolio_id}/update_stock")
def update_stock_action(
    portfolio_id: int,
    stock_id: int = Form(...),
    symbol: str = Form(...),
    buy_date: str = Form(...),
    price: float = Form(...),
    quantity: int = Form(...),
    sector: str = Form(...),
    marketcap: str = Form(...),
    db: Session = Depends(get_db)
):
    logger.info(f"Updating stock: stock_id={stock_id}, symbol={symbol}, portfolio_id={portfolio_id}")
    # Fetch existing to keep current_price or update it logic
    # For simplicity, we just update the editable fields
    stock_data = schemas.StockCreate(
        symbol=symbol,
        buy_date=datetime.strptime(buy_date, '%Y-%m-%d').date(),
        buy_price=price,
        quantity=quantity,
        sector=sector,
        market_cap=marketcap,
        current_price=price # Resetting current price to buy price on edit? Or keep it? 
        # Let's keep it simple and reset or we need a hidden field for current_price
    )
    # Actually schemas.StockCreate requires all fields. 
    # In a real app we would fetch the old stock and only update changed fields.
    # Here I'll just update what's passed.
    crud.update_stock(db, stock_id, stock_data)
    logger.info(f"Stock {symbol} (id={stock_id}) updated successfully")
    return RedirectResponse(url=f"/portfolio/{portfolio_id}", status_code=303)

@router.post("/portfolio/{portfolio_id}/delete")
def delete_portfolio_action(portfolio_id: int, db: Session = Depends(get_db)):
    logger.info(f"Deleting portfolio: portfolio_id={portfolio_id}")
    crud.delete_portfolio(db, portfolio_id)
    logger.info(f"Portfolio {portfolio_id} deleted successfully")
    return RedirectResponse(url="/", status_code=303)


@router.get("/portfolio/{portfolio_id}/stock/{symbol}", response_class=HTMLResponse)
def stock_details_page(request: Request, portfolio_id: int, symbol: str, db: Session = Depends(get_db)):
    """Display stock details page with PNL tiles, chart, and analysis cards."""
    logger.info(f"Accessing stock details: portfolio_id={portfolio_id}, symbol={symbol}")
    
    portfolio = crud.get_portfolio(db, portfolio_id)
    if not portfolio:
        return RedirectResponse(url="/", status_code=303)
    
    # Find the stock in the portfolio
    stock = None
    for s in portfolio.stocks:
        if s.symbol.upper() == symbol.upper():
            stock = s
            break
    
    if not stock:
        return RedirectResponse(url=f"/portfolio/{portfolio_id}", status_code=303)
    
    # Update price
    update_prices([stock])
    
    return templates.TemplateResponse("stock_details.html", {
        "request": request,
        "portfolio": portfolio,
        "stock": stock
    })


@router.get("/api/stock/{symbol}/details")
def get_stock_details_api(symbol: str, buy_price: float = 0, quantity: int = 1, db: Session = Depends(get_db)):
    """
    Get comprehensive stock details including PNL, predictions, fundamentals, technicals, news, and recommendations.
    """
    import numpy as np
    from datetime import timedelta
    from dateutil.relativedelta import relativedelta
    
    logger.info(f"Fetching stock details for {symbol}")
    start_time = time.time()
    
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info
        
        # Current price
        current_price = ticker.fast_info.last_price or info.get('currentPrice', info.get('regularMarketPrice', buy_price))
        
        # Calculate invested and current value
        invested = buy_price * quantity if buy_price > 0 else current_price * quantity
        current_value = current_price * quantity
        
        # Fetch 13 months of monthly data for chart
        end_date = datetime.now()
        start_date = end_date - timedelta(days=395)
        
        hist_monthly = ticker.history(start=start_date.strftime('%Y-%m-%d'), 
                                       end=end_date.strftime('%Y-%m-%d'),
                                       interval='1mo')
        
        # Get daily data for more accurate recent PNL
        hist_daily = ticker.history(period='5d')
        
        # Get yearly data for yearly PNL
        hist_yearly = ticker.history(period='1y')
        
        # Calculate PNL tiles
        day_pnl_pct = 0
        day_pnl_value = 0
        if not hist_daily.empty and len(hist_daily) >= 2:
            prev_close = hist_daily['Close'].iloc[-2]
            curr_close = hist_daily['Close'].iloc[-1]
            day_pnl_pct = ((curr_close - prev_close) / prev_close) * 100
            day_pnl_value = (curr_close - prev_close) * quantity
        
        # Monthly PNL (last 30 days approx)
        month_pnl_pct = 0
        month_pnl_value = 0
        if not hist_monthly.empty and len(hist_monthly) >= 2:
            prev_month = hist_monthly['Close'].iloc[-2]
            curr_month = hist_monthly['Close'].iloc[-1]
            month_pnl_pct = ((curr_month - prev_month) / prev_month) * 100
            month_pnl_value = (curr_month - prev_month) * quantity
        
        # Yearly PNL
        year_pnl_pct = 0
        year_pnl_value = 0
        if not hist_yearly.empty:
            year_start = hist_yearly['Close'].iloc[0]
            year_end = hist_yearly['Close'].iloc[-1]
            year_pnl_pct = ((year_end - year_start) / year_start) * 100
            year_pnl_value = (year_end - year_start) * quantity
        
        # Total PNL (from buy price)
        total_pnl_pct = ((current_price - buy_price) / buy_price) * 100 if buy_price > 0 else 0
        total_pnl_value = (current_price - buy_price) * quantity if buy_price > 0 else 0
        
        # Build monthly data for chart (with month-over-month change)
        monthly_data = []
        values = []
        prev_value = None
        
        if not hist_monthly.empty:
            hist_monthly.index = hist_monthly.index.tz_localize(None)
            for date, row in hist_monthly.iterrows():
                curr_val = row['Close']
                values.append(curr_val)
                
                if prev_value is not None and prev_value > 0:
                    change_pct = ((curr_val - prev_value) / prev_value) * 100
                    change_value = (curr_val - prev_value) * quantity
                else:
                    change_pct = 0
                    change_value = 0
                
                monthly_data.append({
                    'month': date.strftime('%Y-%m'),
                    'label': date.strftime('%b %Y'),
                    'price': round(float(curr_val), 2),
                    'pnl_change_pct': round(float(change_pct), 2),
                    'pnl_change_value': round(float(change_value), 2)
                })
                prev_value = curr_val
        
        # Generate predictions
        forecast_monthly = []
        backtest_monthly = []
        forecast_pnl = {"pct": 0, "value": 0}
        
        if len(values) >= 3:
            values_arr = np.array(values)
            diff = np.diff(values_arr)
            trend = np.mean(diff[-3:]) if len(diff) >= 3 else np.mean(diff)
            
            # Next 3 months forecast
            last_value = values[-1]
            last_date = hist_monthly.index[-1]
            prev_forecast = last_value
            
            for i in range(3):
                dampening = 0.95 ** i
                next_val = prev_forecast + (trend * dampening)
                future_date = last_date + relativedelta(months=i + 1)
                
                change_pct = ((next_val - prev_forecast) / prev_forecast) * 100 if prev_forecast > 0 else 0
                change_value = (next_val - prev_forecast) * quantity
                
                forecast_monthly.append({
                    'month': future_date.strftime('%Y-%m'),
                    'label': future_date.strftime('%b %Y'),
                    'price': round(float(next_val), 2),
                    'pnl_change_pct': round(float(change_pct), 2),
                    'pnl_change_value': round(float(change_value), 2)
                })
                prev_forecast = next_val
            
            # Forecast PNL tile (sum of next 3 months)
            total_forecast_change = sum(f['pnl_change_value'] for f in forecast_monthly)
            total_forecast_pct = (total_forecast_change / (last_value * quantity)) * 100 if last_value > 0 else 0
            forecast_pnl = {
                "pct": round(float(total_forecast_pct), 2),
                "value": round(float(total_forecast_change), 2)
            }
            
            # Past 3 months backtest (predictions for past 3 months)
            if len(values) > 3:
                bt_values = values[:-3]
                bt_diff = np.diff(bt_values)
                bt_trend = np.mean(bt_diff[-3:]) if len(bt_diff) >= 3 else np.mean(bt_diff)
                
                bt_last = bt_values[-1]
                bt_start_idx = len(hist_monthly) - 3
                prev_bt = bt_last
                
                for i in range(3):
                    dampening = 0.95 ** i
                    bt_next = prev_bt + (bt_trend * dampening)
                    bt_date = hist_monthly.index[bt_start_idx + i]
                    
                    bt_change_pct = ((bt_next - prev_bt) / prev_bt) * 100 if prev_bt > 0 else 0
                    bt_change_value = (bt_next - prev_bt) * quantity
                    
                    backtest_monthly.append({
                        'month': bt_date.strftime('%Y-%m'),
                        'label': bt_date.strftime('%b %Y'),
                        'price': round(float(bt_next), 2),
                        'pnl_change_pct': round(float(bt_change_pct), 2),
                        'pnl_change_value': round(float(bt_change_value), 2)
                    })
                    prev_bt = bt_next
        
        # Fundamental analysis
        fundamentals = {
            "market_cap": info.get('marketCap', 0),
            "market_cap_formatted": format_market_cap(info.get('marketCap', 0)),
            "pe_ratio": round(info.get('trailingPE', 0) or 0, 2),
            "forward_pe": round(info.get('forwardPE', 0) or 0, 2),
            "peg_ratio": round(info.get('pegRatio', 0) or 0, 2),
            "price_to_book": round(info.get('priceToBook', 0) or 0, 2),
            "dividend_yield": round((info.get('dividendYield', 0) or 0) * 100, 2),
            "eps": round(info.get('trailingEps', 0) or 0, 2),
            "beta": round(info.get('beta', 0) or 0, 2),
            "52_week_high": round(info.get('fiftyTwoWeekHigh', 0) or 0, 2),
            "52_week_low": round(info.get('fiftyTwoWeekLow', 0) or 0, 2),
            "avg_volume": info.get('averageVolume', 0),
            "revenue": info.get('totalRevenue', 0),
            "profit_margin": round((info.get('profitMargins', 0) or 0) * 100, 2),
            "debt_to_equity": round(info.get('debtToEquity', 0) or 0, 2),
            "return_on_equity": round((info.get('returnOnEquity', 0) or 0) * 100, 2),
            "sector": info.get('sector', 'N/A'),
            "industry": info.get('industry', 'N/A')
        }
        
        # Technical analysis (using available price data)
        technicals = {}
        if not hist_yearly.empty and len(hist_yearly) > 20:
            closes = hist_yearly['Close']
            
            # Moving averages
            technicals['sma_20'] = round(float(closes.tail(20).mean()), 2)
            technicals['sma_50'] = round(float(closes.tail(50).mean()), 2) if len(closes) >= 50 else 0
            technicals['sma_200'] = round(float(closes.tail(200).mean()), 2) if len(closes) >= 200 else 0
            
            # Current price vs MAs
            technicals['price_vs_sma20'] = "Above" if current_price > technicals['sma_20'] else "Below"
            technicals['price_vs_sma50'] = "Above" if current_price > technicals['sma_50'] else "Below"
            
            # RSI (14-day)
            delta = closes.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            technicals['rsi'] = round(float(rsi.iloc[-1]), 2) if not rsi.empty else 0
            
            # RSI interpretation
            if technicals['rsi'] > 70:
                technicals['rsi_signal'] = "Overbought"
            elif technicals['rsi'] < 30:
                technicals['rsi_signal'] = "Oversold"
            else:
                technicals['rsi_signal'] = "Neutral"
            
            # MACD (simplified)
            ema_12 = closes.ewm(span=12, adjust=False).mean()
            ema_26 = closes.ewm(span=26, adjust=False).mean()
            macd = ema_12 - ema_26
            signal = macd.ewm(span=9, adjust=False).mean()
            technicals['macd'] = round(float(macd.iloc[-1]), 2)
            technicals['macd_signal'] = round(float(signal.iloc[-1]), 2)
            technicals['macd_trend'] = "Bullish" if macd.iloc[-1] > signal.iloc[-1] else "Bearish"
            
            # Volatility (30-day std dev annualized)
            returns = closes.pct_change().dropna()
            technicals['volatility'] = round(float(returns.tail(30).std() * np.sqrt(252) * 100), 2)
            
            # Support/Resistance (simplified)
            technicals['support'] = round(float(closes.tail(30).min()), 2)
            technicals['resistance'] = round(float(closes.tail(30).max()), 2)
        
        # News (from yfinance)
        news = []
        try:
            yf_news = ticker.news[:5] if hasattr(ticker, 'news') else []
            for item in yf_news:
                news.append({
                    'title': item.get('title', ''),
                    'publisher': item.get('publisher', ''),
                    'link': item.get('link', ''),
                    'published': datetime.fromtimestamp(item.get('providerPublishTime', 0)).strftime('%Y-%m-%d %H:%M') if item.get('providerPublishTime') else ''
                })
        except Exception as e:
            logger.warning(f"Could not fetch news for {symbol}: {e}")
        
        # Analyst recommendations
        recommendations = {
            "target_high": round(info.get('targetHighPrice', 0) or 0, 2),
            "target_low": round(info.get('targetLowPrice', 0) or 0, 2),
            "target_mean": round(info.get('targetMeanPrice', 0) or 0, 2),
            "target_median": round(info.get('targetMedianPrice', 0) or 0, 2),
            "recommendation": info.get('recommendationKey', 'N/A'),
            "num_analysts": info.get('numberOfAnalystOpinions', 0)
        }
        
        # Calculate upside/downside potential
        if recommendations['target_mean'] > 0 and current_price > 0:
            recommendations['upside_pct'] = round(((recommendations['target_mean'] - current_price) / current_price) * 100, 2)
        else:
            recommendations['upside_pct'] = 0
        
        elapsed = time.time() - start_time
        logger.info(f"Stock details for {symbol} fetched in {elapsed:.2f}s")
        
        return JSONResponse(content={
            "success": True,
            "symbol": symbol.upper(),
            "name": info.get('shortName', info.get('longName', symbol)),
            "current_price": round(current_price, 2),
            "currency": info.get('currency', 'USD'),
            "tiles": {
                "day_pnl": {"pct": round(day_pnl_pct, 2), "value": round(day_pnl_value, 2)},
                "month_pnl": {"pct": round(month_pnl_pct, 2), "value": round(month_pnl_value, 2)},
                "year_pnl": {"pct": round(year_pnl_pct, 2), "value": round(year_pnl_value, 2)},
                "total_pnl": {"pct": round(total_pnl_pct, 2), "value": round(total_pnl_value, 2)},
                "forecast_pnl": forecast_pnl
            },
            "monthly_data": monthly_data,
            "backtest_monthly": backtest_monthly,
            "forecast_monthly": forecast_monthly,
            "fundamentals": fundamentals,
            "technicals": technicals,
            "news": news,
            "recommendations": recommendations
        })
        
    except Exception as e:
        logger.error(f"Error fetching stock details for {symbol}: {e}")
        return JSONResponse(content={"success": False, "error": str(e)}, status_code=500)


def format_market_cap(value):
    """Format market cap to human-readable string."""
    if not value:
        return "N/A"
    if value >= 1e12:
        return f"${value/1e12:.2f}T"
    elif value >= 1e9:
        return f"${value/1e9:.2f}B"
    elif value >= 1e6:
        return f"${value/1e6:.2f}M"
    else:
        return f"${value:,.0f}"
