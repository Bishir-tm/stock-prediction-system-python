# main.py
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import logging
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from contextlib import asynccontextmanager

# Load environment variables from .env file
load_dotenv()

# Import our modules
from database import Database
from data_fetcher import DataFetcher
from ml_model import StockPredictor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Initialize components
db = Database()

# Initialize data fetcher with Alpha Vantage API key
try:
    data_fetcher = DataFetcher(db)
    logging.info("Successfully initialized Alpha Vantage data fetcher")
except ValueError as e:
    logging.error(f"Failed to initialize data fetcher: {e}")
    data_fetcher = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan event handler (replaces deprecated on_event)"""
    # Startup
    logging.info("Starting up Stock Prediction API with Alpha Vantage")
    
    if data_fetcher is None:
        logging.error("Alpha Vantage API key not configured!")
        logging.error("   Set ALPHA_VANTAGE_API_KEY environment variable")
        logging.error("   Get your free API key at: https://www.alphavantage.co/support/#api-key")
    else:
        # Test connection
        try:
            connection_ok = data_fetcher.test_connection()
            if connection_ok:
                logging.info("Alpha Vantage connection successful (free tier)")
            else:
                logging.warning("Alpha Vantage connection test failed")
        except Exception as e:
            logging.error(f"Connection test error: {e}")
    
    yield  # App runs here
    
    # Shutdown
    logging.info("Shutting down Stock Prediction API")

app = FastAPI(
    title="Stock Prediction API", 
    version="2.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
    return {
        "message": "Stock Prediction API with Alpha Vantage", 
        "version": "2.0.0",
        "status": "running",
        "data_provider": "Alpha Vantage",
        "api_key_configured": data_fetcher is not None,
        "tier": "Free Tier (5 requests/minute, 500/day)"
    }

@app.get("/health")
def health_check():
    """Health check endpoint that tests Alpha Vantage connection"""
    if data_fetcher is None:
        return {
            "status": "unhealthy",
            "error": "Alpha Vantage API key not configured",
            "alpha_vantage": "not_configured",
            "timestamp": datetime.now().isoformat(),
            "instructions": "Set ALPHA_VANTAGE_API_KEY environment variable. Get free key at https://www.alphavantage.co/support/#api-key"
        }
    
    try:
        connection_ok = data_fetcher.test_connection()
        return {
            "status": "healthy" if connection_ok else "degraded",
            "alpha_vantage": "connected" if connection_ok else "connection_issues",
            "api_key_configured": True,
            "tier": "free",
            "rate_limits": "5 requests/minute, 500 requests/day",
            "timestamp": datetime.now().isoformat(),
            "note": "Using Alpha Vantage Free Tier - limited to last 100 data points per request"
        }
    except Exception as e:
        logging.error(f"Health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "alpha_vantage": "error",
            "timestamp": datetime.now().isoformat()
        }

@app.get("/stock/{symbol}/data")
def get_stock_data(symbol: str, limit: Optional[int] = 100):
    """Get historical stock data with Alpha Vantage"""
    if data_fetcher is None:
        raise HTTPException(
            status_code=503, 
            detail="Alpha Vantage API not configured. Please set ALPHA_VANTAGE_API_KEY environment variable."
        )
    
    try:
        symbol = symbol.upper().strip()
        
        # Validate symbol format
        if not symbol or len(symbol) > 5 or not symbol.replace('.', '').isalpha():
            raise HTTPException(status_code=400, detail="Invalid stock symbol format")
        
        # Free tier is limited to 100 data points, so cap the limit
        limit = min(limit or 100, 100)
        
        logging.info(f"Requesting data for symbol: {symbol} (free tier, max 100 points)")
        
        # Fetch data with retry logic
        data = data_fetcher.get_latest_data(symbol, days=limit)
        
        if data.empty:
            raise HTTPException(
                status_code=404, 
                detail=f"No data available for symbol {symbol}. The symbol might be invalid or not supported by Alpha Vantage."
            )
        
        # Convert to list of dictionaries with better date handling
        records = []
        for _, row in data.iterrows():
            try:
                # Handle different date formats
                date_value = row.get('date')
                if date_value is None:
                    date_value = row.name  # Use index if date column missing
                
                # Convert to string format
                if hasattr(date_value, 'strftime'):
                    date_str = date_value.strftime('%Y-%m-%d')
                else:
                    date_str = str(date_value)[:10]  # Take first 10 chars for date
                
                records.append({
                    "date": date_str,
                    "open": float(row.get('open', 0)),
                    "high": float(row.get('high', 0)),
                    "low": float(row.get('low', 0)),
                    "close": float(row.get('close', 0)),
                    "volume": int(row.get('volume', 0))
                })
            except Exception as row_error:
                logging.warning(f"Skipping row due to error: {row_error}")
                continue
        
        if not records:
            raise HTTPException(
                status_code=404, 
                detail=f"No valid data records found for {symbol}"
            )
        
        # Sort by date and limit results
        records.sort(key=lambda x: x['date'])
        if limit:
            records = records[-limit:]
        
        return {
            "symbol": symbol,
            "data": records,
            "count": len(records),
            "latest_date": records[-1]["date"] if records else None,
            "data_source": "Alpha Vantage",
            "tier": "free",
            "note": f"Free tier limited to last {len(records)} data points"
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        logging.error(f"ValueError for {symbol}: {e}")
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logging.error(f"Unexpected error getting stock data for {symbol}: {e}")
        error_msg = str(e).lower()
        
        if "rate limit" in error_msg or "api call frequency" in error_msg:
            raise HTTPException(
                status_code=429, 
                detail="Alpha Vantage API rate limit exceeded. Please wait a minute before trying again."
            )
        elif "invalid api" in error_msg:
            raise HTTPException(
                status_code=401,
                detail="Invalid Alpha Vantage API key. Please check your API key configuration."
            )
        elif "premium" in error_msg:
            raise HTTPException(
                status_code=402,
                detail="This feature requires Alpha Vantage premium subscription."
            )
        else:
            raise HTTPException(
                status_code=500, 
                detail=f"Internal server error while fetching data for {symbol}. Please try again later."
            )

@app.post("/predict")
def predict_stock(request: PredictionRequest):
    """Make stock price prediction with Alpha Vantage data"""
    if data_fetcher is None:
        raise HTTPException(
            status_code=503, 
            detail="Alpha Vantage API not configured. Please set ALPHA_VANTAGE_API_KEY environment variable."
        )
    
    try:
        symbol = request.symbol.upper().strip()
        
        if not symbol or len(symbol) > 5 or not symbol.replace('.', '').isalpha():
            raise HTTPException(status_code=400, detail="Invalid stock symbol format")
        
        logging.info(f"Making prediction for {symbol}")
        
        # Fetch latest data (limited to 100 points on free tier)
        data = data_fetcher.get_latest_data(symbol, days=100)
        
        if len(data) < 30:
            raise HTTPException(
                status_code=400, 
                detail=f"Insufficient historical data for prediction. Need at least 30 days, got {len(data)}. Free tier provides max 100 data points."
            )
        
        # Initialize and train model
        predictor = StockPredictor()
        
        try:
            model_name, score = predictor.train_models(data)
        except Exception as model_error:
            logging.error(f"Model training failed for {symbol}: {model_error}")
            raise HTTPException(
                status_code=500,
                detail="Failed to train prediction model. Please try again later."
            )
        
        # Make prediction
        try:
            prediction = predictor.predict(data, days_ahead=request.days_ahead)
        except Exception as pred_error:
            logging.error(f"Prediction failed for {symbol}: {pred_error}")
            raise HTTPException(
                status_code=500,
                detail="Failed to generate prediction. Please try again later."
            )
        
        # Store prediction in database
        try:
            prediction_date = datetime.now().date() + timedelta(days=1)
            db.insert_prediction(
                symbol, 
                prediction_date, 
                prediction['predicted_price'], 
                model_name
            )
        except Exception as db_error:
            logging.warning(f"Failed to store prediction in database: {db_error}")
            # Don't fail the request if DB storage fails
        
        return {
            "symbol": symbol,
            "prediction": prediction,
            "training_score": float(score) if score != float('inf') else None,
            "data_points_used": len(data),
            "timestamp": datetime.now().isoformat(),
            "data_source": "Alpha Vantage",
            "tier": "free",
            "note": f"Prediction based on {len(data)} data points (free tier limitation)"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Unexpected error making prediction for {symbol}: {e}")
        error_msg = str(e).lower()
        
        if "rate limit" in error_msg or "api call frequency" in error_msg:
            raise HTTPException(
                status_code=429, 
                detail="Alpha Vantage API rate limit exceeded. Please wait before trying again."
            )
        elif "premium" in error_msg:
            raise HTTPException(
                status_code=402,
                detail="This feature requires Alpha Vantage premium subscription."
            )
        else:
            raise HTTPException(
                status_code=500, 
                detail="Internal server error during prediction. Please try again later."
            )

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
        ],
        "note": "Alpha Vantage free tier supports most US stocks with last 100 data points each.",
        "tier": "free"
    }

@app.get("/stock/{symbol}/info")
def get_stock_info(symbol: str):
    """Get basic stock information (limited on free tier)"""
    if data_fetcher is None:
        raise HTTPException(
            status_code=503, 
            detail="Alpha Vantage API not configured."
        )
    
    try:
        symbol = symbol.upper().strip()
        info = data_fetcher.get_stock_info(symbol)
        info["tier"] = "free"
        info["note"] = "Company details limited on free tier"
        return info
        
    except Exception as e:
        error_msg = str(e).lower()
        if "rate limit" in error_msg:
            raise HTTPException(status_code=429, detail="API rate limit exceeded")
        elif "premium" in error_msg:
            raise HTTPException(status_code=402, detail="Company information requires premium subscription")
        else:
            raise HTTPException(status_code=500, detail=f"Error fetching info for {symbol}")

@app.get("/test/{symbol}")
def test_stock_symbol(symbol: str):
    """Test if a stock symbol can be fetched (useful for debugging)"""
    if data_fetcher is None:
        return {
            "symbol": symbol,
            "can_fetch": False,
            "error": "Alpha Vantage API not configured"
        }
    
    try:
        symbol = symbol.upper().strip()
        
        # Test basic info fetch
        ticker_info = data_fetcher.get_stock_info(symbol)
        
        # Try to get small amount of data
        test_data = data_fetcher.get_latest_data(symbol, days=5)
        
        return {
            "symbol": symbol,
            "info": ticker_info,
            "test_data_points": len(test_data),
            "can_fetch": True,
            "latest_date": str(test_data['date'].iloc[-1]) if len(test_data) > 0 else None,
            "data_source": "Alpha Vantage",
            "tier": "free"
        }
        
    except Exception as e:
        return {
            "symbol": symbol,
            "can_fetch": False,
            "error": str(e),
            "data_source": "Alpha Vantage",
            "tier": "free"
        }

@app.get("/api-info")
def get_api_info():
    """Get information about Alpha Vantage API usage"""
    return {
        "data_provider": "Alpha Vantage",
        "api_key_required": True,
        "current_tier": "free",
        "rate_limits": {
            "free_tier": "5 requests per minute, 500 requests per day",
            "data_points": "Last 100 data points per request",
            "premium_tiers": "Available for higher limits and more data"
        },
        "data_available": [
            "Daily stock prices (basic OHLCV)",
            "Last 100 data points per symbol",
            "Popular US stocks",
            "Real-time and historical data"
        ],
        "limitations": [
            "No adjusted close prices",
            "No dividend or split data", 
            "No company fundamentals",
            "Limited intraday data"
        ],
        "get_api_key": "https://www.alphavantage.co/support/#api-key",
        "documentation": "https://www.alphavantage.co/documentation/",
        "supported_markets": "US stocks primarily, some international coverage",
        "upgrade_info": "https://www.alphavantage.co/premium/"
    }

@app.get("/database/stats")
def get_database_stats():
    """Get database statistics"""
    try:
        stats = db.get_database_stats()
        return {
            "database": stats,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting database stats: {e}")

@app.get("/predictions/{symbol}")
def get_predictions_for_symbol(symbol: str, limit: Optional[int] = 10):
    """Get predictions for a specific symbol"""
    try:
        symbol = symbol.upper().strip()
        predictions = db.get_predictions(symbol=symbol, limit=limit)
        
        return {
            "symbol": symbol,
            "predictions": predictions.to_dict('records') if not predictions.empty else [],
            "count": len(predictions),
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting predictions for {symbol}: {e}")

# Background task to warm up the cache (very limited due to rate limits)
async def warm_up_cache():
    """Pre-fetch data for one popular stock (limited due to rate limits)"""
    if data_fetcher is None:
        return
        
    # Only warm up one symbol to avoid rate limits
    try:
        logging.info("Warming up cache for AAPL")
        data_fetcher.get_latest_data("AAPL", days=50)
        logging.info("Cache warmup completed")
    except Exception as e:
        logging.warning(f"Failed to warm up cache: {e}")

# This is the correct way to run the server for development
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)