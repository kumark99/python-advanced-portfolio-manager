from sqlalchemy.orm import Session
from app import crud, models, schemas
from app.database import SessionLocal, engine
from datetime import date, timedelta
import random

# Create tables if they don't exist
models.Base.metadata.create_all(bind=engine)

db = SessionLocal()

def seed():
    # Calculate date 2 years ago
    two_years_ago = date.today() - timedelta(days=730)
    
    # Portfolio 1: Tech Giants
    p1_data = schemas.PortfolioCreate(
        name="Tech Giants Growth",
        description="Top technology companies focusing on growth and AI."
    )
    p1 = crud.create_portfolio(db, p1_data)
    print(f"Created Portfolio: {p1.name}")

    tech_stocks = [
        {"symbol": "AAPL", "price": 150.00, "qty": 50, "sector": "Technology", "mcap": "LARGECAP"},
        {"symbol": "MSFT", "price": 280.00, "qty": 40, "sector": "Technology", "mcap": "LARGECAP"},
        {"symbol": "GOOGL", "price": 120.00, "qty": 60, "sector": "Communication Services", "mcap": "LARGECAP"},
        {"symbol": "AMZN", "price": 130.00, "qty": 55, "sector": "Consumer Cyclical", "mcap": "LARGECAP"},
        {"symbol": "NVDA", "price": 250.00, "qty": 30, "sector": "Technology", "mcap": "LARGECAP"},
        {"symbol": "TSLA", "price": 200.00, "qty": 45, "sector": "Consumer Cyclical", "mcap": "LARGECAP"},
        {"symbol": "META", "price": 220.00, "qty": 35, "sector": "Communication Services", "mcap": "LARGECAP"},
        {"symbol": "AMD", "price": 90.00, "qty": 80, "sector": "Technology", "mcap": "LARGECAP"},
        {"symbol": "CRM", "price": 180.00, "qty": 25, "sector": "Technology", "mcap": "LARGECAP"},
        {"symbol": "ADBE", "price": 450.00, "qty": 15, "sector": "Technology", "mcap": "LARGECAP"},
    ]

    for s in tech_stocks:
        stock_data = schemas.StockCreate(
            symbol=s["symbol"],
            buy_date=two_years_ago,
            buy_price=s["price"],
            quantity=s["qty"],
            sector=s["sector"],
            market_cap=s["mcap"],
            current_price=s["price"] * random.uniform(1.2, 1.8) # Simulate growth
        )
        crud.create_portfolio_stock(db, stock_data, p1.id)
        print(f"  Added {s['symbol']} to {p1.name}")

    # Portfolio 2: Dividend Aristocrats
    p2_data = schemas.PortfolioCreate(
        name="Dividend Aristocrats",
        description="Stable companies with a history of paying dividends."
    )
    p2 = crud.create_portfolio(db, p2_data)
    print(f"Created Portfolio: {p2.name}")

    div_stocks = [
        {"symbol": "JPM", "price": 140.00, "qty": 60, "sector": "Financial Services", "mcap": "LARGECAP"},
        {"symbol": "JNJ", "price": 160.00, "qty": 50, "sector": "Healthcare", "mcap": "LARGECAP"},
        {"symbol": "PG", "price": 145.00, "qty": 55, "sector": "Consumer Defensive", "mcap": "LARGECAP"},
        {"symbol": "KO", "price": 58.00, "qty": 100, "sector": "Consumer Defensive", "mcap": "LARGECAP"},
        {"symbol": "PEP", "price": 170.00, "qty": 40, "sector": "Consumer Defensive", "mcap": "LARGECAP"},
        {"symbol": "XOM", "price": 100.00, "qty": 80, "sector": "Energy", "mcap": "LARGECAP"},
        {"symbol": "CVX", "price": 150.00, "qty": 60, "sector": "Energy", "mcap": "LARGECAP"},
        {"symbol": "VZ", "price": 35.00, "qty": 150, "sector": "Communication Services", "mcap": "LARGECAP"},
        {"symbol": "T", "price": 18.00, "qty": 200, "sector": "Communication Services", "mcap": "LARGECAP"},
        {"symbol": "MCD", "price": 260.00, "qty": 30, "sector": "Consumer Cyclical", "mcap": "LARGECAP"},
    ]

    for s in div_stocks:
        stock_data = schemas.StockCreate(
            symbol=s["symbol"],
            buy_date=two_years_ago,
            buy_price=s["price"],
            quantity=s["qty"],
            sector=s["sector"],
            market_cap=s["mcap"],
            current_price=s["price"] * random.uniform(1.05, 1.2) # Moderate growth
        )
        crud.create_portfolio_stock(db, stock_data, p2.id)
        print(f"  Added {s['symbol']} to {p2.name}")

    db.close()

if __name__ == "__main__":
    seed()
