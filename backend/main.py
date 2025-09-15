# main.py
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import logging
from datetime import datetime, timedelta

# Import our modules
from database import Database
from data_fetcher import DataFetcher
from ml_model import StockPredictor

# Configure logging
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Stock Prediction API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize components
db = Database()
data_fetcher = DataFetcher(db)

class PredictionRequest(BaseModel):
    symbol: str
    days_ahead: Optional[int] = 1

class StockData(BaseModel):
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int

@app.get("/")
def read_root():
    return {"message": "Stock Prediction API", "version": "1.0.0"}

@app.get("/stock/{symbol}/data")
def get_stock_data(symbol: str, limit: Optional[int] = 100):
    """Get historical stock data"""
    try:
        symbol = symbol.upper()
        
        # Fetch fresh data
        data = data_fetcher.get_latest_data(symbol, days=limit)
        
        if data.empty:
            raise HTTPException(status_code=404, detail=f"No data found for symbol {symbol}")
        
        # Convert to list of dictionaries
        records = []
        for _, row in data.iterrows():
            records.append({
                "date": str(row['date']) if 'date' in row else str(row.name),
                "open": float(row['open']),
                "high": float(row['high']),
                "low": float(row['low']),
                "close": float(row['close']),
                "volume": int(row['volume'])
            })
        
        return {
            "symbol": symbol,
            "data": records[-limit:] if limit else records,
            "count": len(records)
        }
        
    except Exception as e:
        logging.error(f"Error getting stock data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/predict")
def predict_stock(request: PredictionRequest):
    """Make stock price prediction"""
    try:
        symbol = request.symbol.upper()
        
        # Fetch latest data
        data = data_fetcher.get_latest_data(symbol, days=252)
        
        if len(data) < 50:
            raise HTTPException(status_code=400, detail="Not enough historical data for prediction")
        
        # Initialize and train model
        predictor = StockPredictor()
        model_name, score = predictor.train_models(data)
        
        # Make prediction
        prediction = predictor.predict(data, days_ahead=request.days_ahead)
        
        # Store prediction in database
        prediction_date = datetime.now().date() + timedelta(days=1)
        db.insert_prediction(
            symbol, 
            prediction_date, 
            prediction['predicted_price'], 
            model_name
        )
        
        return {
            "symbol": symbol,
            "prediction": prediction,
            "training_score": float(score),
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logging.error(f"Error making prediction: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/popular-stocks")
def get_popular_stocks():
    """Get list of popular stock symbols"""
    return {
        "stocks": [
            {"symbol": "AAPL", "name": "Apple Inc."},
            {"symbol": "GOOGL", "name": "Alphabet Inc."},
            {"symbol": "MSFT", "name": "Microsoft Corporation"},
            {"symbol": "AMZN", "name": "Amazon.com Inc."},
            {"symbol": "TSLA", "name": "Tesla Inc."},
            {"symbol": "META", "name": "Meta Platforms Inc."},
            {"symbol": "NVDA", "name": "NVIDIA Corporation"},
            {"symbol": "NFLX", "name": "Netflix Inc."},
            {"symbol": "AMD", "name": "Advanced Micro Devices"},
            {"symbol": "INTC", "name": "Intel Corporation"}
        ]
    }

# This is the correct way to run the server for development
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)