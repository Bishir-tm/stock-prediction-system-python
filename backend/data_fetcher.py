# data_fetcher.py
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import logging

class DataFetcher:
    def __init__(self, db):
        self.db = db
    
    def fetch_stock_data(self, symbol, period="1y"):
        try:
            ticker = yf.Ticker(symbol)
            data = ticker.history(period=period)
            
            if data.empty:
                raise ValueError(f"No data found for symbol {symbol}")
            
            # Clean column names
            data.columns = [col.lower() for col in data.columns]
            data = data.rename(columns={'adj close': 'adj_close'})
            
            # Store in database
            self.db.insert_stock_data(symbol, data)
            
            return data
        except Exception as e:
            logging.error(f"Error fetching data for {symbol}: {e}")
            raise
    
    def get_latest_data(self, symbol, days=252):  # ~1 year of trading days
        # Try to get from database first
        db_data = self.db.get_stock_data(symbol, limit=days)
        
        if len(db_data) < days // 2:  # If not enough data, fetch fresh
            return self.fetch_stock_data(symbol, period="2y")
        
        return db_data.sort_values('date')
