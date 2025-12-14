from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from typing import List
from .. import crud, models, schemas
from ..database import SessionLocal, engine
import pandas as pd
import io
import logging

# Configure logger for this module
logger = logging.getLogger(__name__)

models.Base.metadata.create_all(bind=engine)

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/portfolios/", response_model=schemas.Portfolio)
def create_portfolio(portfolio: schemas.PortfolioCreate, db: Session = Depends(get_db)):
    logger.info(f"API: Creating portfolio: name='{portfolio.name}'")
    result = crud.create_portfolio(db=db, portfolio=portfolio)
    logger.info(f"API: Portfolio created successfully: id={result.id}")
    return result

@router.get("/portfolios/", response_model=List[schemas.Portfolio])
def read_portfolios(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    logger.info(f"API: Fetching portfolios: skip={skip}, limit={limit}")
    portfolios = crud.get_portfolios(db, skip=skip, limit=limit)
    logger.info(f"API: Retrieved {len(portfolios)} portfolios")
    return portfolios

@router.get("/portfolios/{portfolio_id}", response_model=schemas.Portfolio)
def read_portfolio(portfolio_id: int, db: Session = Depends(get_db)):
    logger.info(f"API: Fetching portfolio: portfolio_id={portfolio_id}")
    db_portfolio = crud.get_portfolio(db, portfolio_id=portfolio_id)
    if db_portfolio is None:
        logger.warning(f"API: Portfolio not found: portfolio_id={portfolio_id}")
        raise HTTPException(status_code=404, detail="Portfolio not found")
    logger.info(f"API: Portfolio retrieved: id={portfolio_id}, name='{db_portfolio.name}'")
    return db_portfolio

@router.post("/portfolios/{portfolio_id}/stocks/", response_model=schemas.Stock)
def create_stock_for_portfolio(
    portfolio_id: int, stock: schemas.StockCreate, db: Session = Depends(get_db)
):
    logger.info(f"API: Adding stock to portfolio: portfolio_id={portfolio_id}, symbol={stock.symbol}")
    result = crud.create_portfolio_stock(db=db, stock=stock, portfolio_id=portfolio_id)
    logger.info(f"API: Stock added successfully: id={result.id}, symbol={stock.symbol}")
    return result

@router.post("/portfolios/{portfolio_id}/import_csv/")
async def import_stocks_csv(portfolio_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    logger.info(f"API: Importing CSV for portfolio: portfolio_id={portfolio_id}, filename={file.filename}")
    contents = await file.read()
    df = pd.read_csv(io.BytesIO(contents))
    logger.info(f"API: CSV contains {len(df)} rows")
    
    # Expected columns: symbol,buy_date,price,quantity,sector,marketcap
    # Map to schema
    created_stocks = []
    for index, row in df.iterrows():
        stock_data = schemas.StockCreate(
            symbol=row['symbol'],
            buy_date=pd.to_datetime(row['buy_date']).date(),
            buy_price=float(row['price']),
            quantity=int(row['quantity']),
            sector=row['sector'],
            market_cap=float(row['marketcap']),
            current_price=float(row['price']) # Default to buy price if not known
        )
        created_stocks.append(crud.create_portfolio_stock(db=db, stock=stock_data, portfolio_id=portfolio_id))
        logger.debug(f"API: Imported stock: {row['symbol']}")
    
    logger.info(f"API: CSV import completed: {len(created_stocks)} stocks imported for portfolio {portfolio_id}")
    return {"message": f"Imported {len(created_stocks)} stocks successfully"}
