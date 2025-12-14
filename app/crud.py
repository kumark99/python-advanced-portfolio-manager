from sqlalchemy.orm import Session
from . import models, schemas
import random
import logging

# Configure logger for this module
logger = logging.getLogger(__name__)

def get_portfolio(db: Session, portfolio_id: int):
    logger.debug(f"Fetching portfolio: portfolio_id={portfolio_id}")
    portfolio = db.query(models.Portfolio).filter(models.Portfolio.id == portfolio_id).first()
    if portfolio:
        logger.debug(f"Portfolio found: id={portfolio_id}, name='{portfolio.name}'")
    else:
        logger.warning(f"Portfolio not found: portfolio_id={portfolio_id}")
    return portfolio

def get_portfolios(db: Session, skip: int = 0, limit: int = 100):
    logger.debug(f"Fetching portfolios: skip={skip}, limit={limit}")
    portfolios = db.query(models.Portfolio).offset(skip).limit(limit).all()
    logger.debug(f"Retrieved {len(portfolios)} portfolios")
    return portfolios

def create_portfolio(db: Session, portfolio: schemas.PortfolioCreate):
    logger.info(f"Creating portfolio: name='{portfolio.name}'")
    db_portfolio = models.Portfolio(name=portfolio.name, description=portfolio.description)
    db.add(db_portfolio)
    db.commit()
    db.refresh(db_portfolio)
    logger.info(f"Portfolio created: id={db_portfolio.id}, name='{db_portfolio.name}'")
    return db_portfolio

def create_portfolio_stock(db: Session, stock: schemas.StockCreate, portfolio_id: int):
    logger.info(f"Adding stock to portfolio: symbol={stock.symbol}, portfolio_id={portfolio_id}")
    # Mock current price if 0, for demo purposes to show PNL
    current_price = stock.current_price
    if current_price == 0:
        current_price = stock.buy_price * random.uniform(0.8, 1.2) # Random +/- 20%
        logger.debug(f"Generated mock current price for {stock.symbol}: ${current_price:.2f}")

    db_stock = models.Stock(**stock.dict(exclude={'current_price'}), current_price=current_price, portfolio_id=portfolio_id)
    db.add(db_stock)
    db.commit()
    db.refresh(db_stock)
    logger.info(f"Stock added: id={db_stock.id}, symbol={stock.symbol}, qty={stock.quantity}, buy_price=${stock.buy_price}")
    return db_stock

def update_stock(db: Session, stock_id: int, stock: schemas.StockCreate):
    logger.info(f"Updating stock: stock_id={stock_id}")
    db_stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if db_stock:
        old_symbol = db_stock.symbol
        for key, value in stock.dict().items():
            setattr(db_stock, key, value)
        db.commit()
        db.refresh(db_stock)
        logger.info(f"Stock updated: id={stock_id}, symbol={db_stock.symbol}")
    else:
        logger.warning(f"Stock not found for update: stock_id={stock_id}")
    return db_stock

def delete_stock(db: Session, stock_id: int):
    logger.info(f"Deleting stock: stock_id={stock_id}")
    db_stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if db_stock:
        symbol = db_stock.symbol
        db.delete(db_stock)
        db.commit()
        logger.info(f"Stock deleted: id={stock_id}, symbol={symbol}")
    else:
        logger.warning(f"Stock not found for deletion: stock_id={stock_id}")
    return True

def delete_portfolio(db: Session, portfolio_id: int):
    logger.info(f"Deleting portfolio: portfolio_id={portfolio_id}")
    db_portfolio = db.query(models.Portfolio).filter(models.Portfolio.id == portfolio_id).first()
    if db_portfolio:
        name = db_portfolio.name
        stock_count = len(db_portfolio.stocks) if db_portfolio.stocks else 0
        db.delete(db_portfolio)
        db.commit()
        logger.info(f"Portfolio deleted: id={portfolio_id}, name='{name}', stocks_removed={stock_count}")
    else:
        logger.warning(f"Portfolio not found for deletion: portfolio_id={portfolio_id}")
    return True
