from sqlalchemy import Column, Integer, String, Float, Date, ForeignKey
from sqlalchemy.orm import relationship
from .database import Base
import datetime

class Portfolio(Base):
    __tablename__ = "portfolios"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    description = Column(String)
    created_at = Column(Date, default=datetime.date.today)

    stocks = relationship("Stock", back_populates="portfolio", cascade="all, delete-orphan")

class Stock(Base):
    __tablename__ = "stocks"

    id = Column(Integer, primary_key=True, index=True)
    portfolio_id = Column(Integer, ForeignKey("portfolios.id"))
    symbol = Column(String, index=True)
    buy_date = Column(Date)
    buy_price = Column(Float)
    quantity = Column(Integer)
    sector = Column(String)
    market_cap = Column(String) # LARGECAP, MIDCAP, SMALLCAP
    current_price = Column(Float, default=0.0) # For PNL calculation simulation

    portfolio = relationship("Portfolio", back_populates="stocks")
