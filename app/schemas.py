from pydantic import BaseModel
from typing import List, Optional
from datetime import date

class StockBase(BaseModel):
    symbol: str
    buy_date: date
    buy_price: float
    quantity: int
    sector: str
    market_cap: str
    current_price: Optional[float] = 0.0

class StockCreate(StockBase):
    pass

class Stock(StockBase):
    id: int
    portfolio_id: int

    class Config:
        orm_mode = True

class PortfolioBase(BaseModel):
    name: str
    description: Optional[str] = None

class PortfolioCreate(PortfolioBase):
    pass

class Portfolio(PortfolioBase):
    id: int
    created_at: date
    stocks: List[Stock] = []

    class Config:
        orm_mode = True
