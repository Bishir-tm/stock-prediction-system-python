# data_fetcher.py
import pandas as pd
from datetime import datetime, timedelta
import logging
import time
import os
from alpha_vantage.timeseries import TimeSeries
from alpha_vantage.fundamentaldata import FundamentalData

class DataFetcher:
    def __init__(self, db, api_key=None):
        self.db = db
        
        # Get API key from environment variable or parameter
        self.api_key = api_key or os.getenv('ALPHA_VANTAGE_API_KEY')
        
        if not self.api_key:
            raise ValueError(
                "Alpha Vantage API key is required. "
                "Set ALPHA_VANTAGE_API_KEY environment variable or pass api_key parameter. "
                "Get your free API key at: https://www.alphavantage.co/support/#api-key"
            )
        
        # Initialize Alpha Vantage clients
        # output_format='pandas' returns DataFrames directly
        self.ts = TimeSeries(key=self.api_key, output_format='pandas')
        self.fd = FundamentalData(key=self.api_key, output_format='pandas')
        
        # Rate limiting: Alpha Vantage free tier allows 5 API requests per minute
        self.last_request_time = 0
        self.min_request_interval = 12  # 12 seconds between requests to stay under 5/minute
    
    def _rate_limit(self):
        """Implement rate limiting to avoid hitting API limits"""
        current_time = time.time()
        time_since_last_request = current_time - self.last_request_time
        
        if time_since_last_request < self.min_request_interval:
            sleep_time = self.min_request_interval - time_since_last_request
            logging.info(f"Rate limiting: sleeping for {sleep_time:.1f} seconds")
            time.sleep(sleep_time)
        
        self.last_request_time = time.time()
    
    def fetch_stock_data(self, symbol, outputsize="compact", max_retries=3):
        """
        Fetch daily stock data from Alpha Vantage
        
        Args:
            symbol (str): Stock symbol (e.g., 'AAPL')
            outputsize (str): 'compact' returns last 100 data points, 'full' returns full dataset (premium)
            max_retries (int): Number of retry attempts
        """
        
        for attempt in range(max_retries):
            try:
                logging.info(f"Attempting to fetch data for {symbol} (attempt {attempt + 1}/{max_retries})")
                
                # Add delay between attempts
                if attempt > 0:
                    wait_time = 2 ** attempt  # Exponential backoff: 2, 4, 8 seconds
                    logging.info(f"Waiting {wait_time} seconds before retry...")
                    time.sleep(wait_time)
                
                # Apply rate limiting
                self._rate_limit()
                
                # Use get_daily instead of get_daily_adjusted for free tier
                # get_daily_adjusted is premium, get_daily is free
                try:
                    # First try the free daily endpoint
                    data, metadata = self.ts.get_daily(symbol=symbol, outputsize=outputsize)
                except Exception as e:
                    if "premium" in str(e).lower():
                        logging.info("Daily adjusted is premium, using basic daily data")
                        data, metadata = self.ts.get_daily(symbol=symbol, outputsize=outputsize)
                    else:
                        raise
                
                if data.empty:
                    if attempt < max_retries - 1:
                        logging.warning(f"No data returned for {symbol}, retrying...")
                        continue
                    else:
                        raise ValueError(f"No data found for symbol {symbol}")
                
                # Alpha Vantage basic daily returns data with columns:
                # '1. open', '2. high', '3. low', '4. close', '5. volume'
                
                # Rename columns to match our expected format
                data = data.rename(columns={
                    '1. open': 'open',
                    '2. high': 'high',
                    '3. low': 'low',
                    '4. close': 'close',
                    '5. volume': 'volume'
                })
                
                # For free tier, we don't get adjusted close, so use regular close
                data['adj_close'] = data['close']
                data['dividend'] = 0.0
                data['split_coeff'] = 1.0
                
                # Reset index to get date as a column
                data = data.reset_index()
                data = data.rename(columns={'index': 'date'})
                
                # Sort by date (oldest first)
                data = data.sort_values('date')
                
                # Convert volume to integer
                data['volume'] = data['volume'].astype(int)
                
                # Validate data quality
                if len(data) < 5:
                    raise ValueError(f"Insufficient data for {symbol}: only {len(data)} records")
                
                # Check for valid price data
                if data['close'].isna().all():
                    raise ValueError(f"All closing prices are NaN for {symbol}")
                
                logging.info(f"Successfully fetched {len(data)} records for {symbol}")
                
                # Store in database
                try:
                    self.db.insert_stock_data(symbol, data)
                    logging.info(f"Data stored in database for {symbol}")
                except Exception as db_error:
                    logging.warning(f"Failed to store data in database: {db_error}")
                    # Don't fail the fetch if database storage fails
                
                return data
                
            except Exception as e:
                error_msg = str(e).lower()
                logging.error(f"Attempt {attempt + 1} failed for {symbol}: {e}")
                
                # Check for specific Alpha Vantage error types
                if "invalid api call" in error_msg or "symbol" in error_msg and "not found" in error_msg:
                    raise ValueError(f"Symbol {symbol} not found or invalid API call")
                elif "api call frequency" in error_msg or "rate limit" in error_msg:
                    if attempt < max_retries - 1:
                        logging.warning("Hit rate limit, waiting longer before retry...")
                        time.sleep(60)  # Wait 1 minute for rate limit reset
                        continue
                    else:
                        raise ValueError("API rate limit exceeded. Please try again later.")
                elif "thank you for using alpha vantage" in error_msg:
                    # This indicates API key might be invalid or expired
                    raise ValueError("Invalid Alpha Vantage API key or daily limit exceeded")
                elif "premium" in error_msg:
                    if attempt < max_retries - 1:
                        logging.warning("Premium endpoint accessed, retrying with free endpoints...")
                        continue
                    else:
                        raise ValueError("This feature requires Alpha Vantage premium subscription")
                
                if attempt >= max_retries - 1:
                    logging.error(f"All {max_retries} attempts failed for {symbol}")
                    raise
    
    def get_latest_data(self, symbol, days=100):
        """Get latest data with improved fallback logic - using compact for free tier"""
        try:
            # Try to get from database first
            db_data = self.db.get_stock_data(symbol, limit=days)
            
            # Check if we have recent and sufficient data
            if len(db_data) > 0:
                try:
                    db_data['date'] = pd.to_datetime(db_data['date'])
                    latest_date = db_data['date'].max()
                    days_old = (datetime.now() - latest_date).days
                    
                    # Use cached data if it's recent enough and sufficient
                    if days_old <= 1 and len(db_data) >= min(days // 2, 30):
                        logging.info(f"Using cached data for {symbol} ({len(db_data)} records, {days_old} days old)")
                        return db_data.sort_values('date')
                except Exception as date_error:
                    logging.warning(f"Error processing cached data dates: {date_error}")
            
            # Fetch fresh data if cache is stale or insufficient
            logging.info(f"Fetching fresh data for {symbol} from Alpha Vantage")
            
            # For free tier, always use compact (last 100 data points)
            fresh_data = self.fetch_stock_data(symbol, outputsize="compact")
            
            if len(fresh_data) >= 20:  # Minimum viable data
                logging.info(f"Successfully got {len(fresh_data)} records")
                return fresh_data
                        
            # Final fallback: return whatever we have in DB, even if old
            if len(db_data) > 10:
                logging.warning(f"Using old database data for {symbol} as last resort")
                return db_data.sort_values('date')
            
            raise ValueError(f"Could not obtain sufficient data for {symbol}")
            
        except Exception as e:
            logging.error(f"Error in get_latest_data for {symbol}: {e}")
            raise
    
    def test_connection(self):
        """Test if we can fetch data from Alpha Vantage using free tier endpoints"""
        try:
            logging.info("Testing Alpha Vantage connection with free tier...")
            
            # Apply rate limiting
            self._rate_limit()
            
            # Test with a very reliable symbol using free endpoint
            # Use get_daily instead of get_daily_adjusted for free tier
            test_data, metadata = self.ts.get_daily(symbol="MSFT", outputsize="compact")
            
            if not test_data.empty:
                logging.info("Alpha Vantage connection test: PASSED (free tier)")
                return True
            else:
                logging.error("Alpha Vantage connection test: FAILED - No data returned")
                return False
                
        except Exception as e:
            error_msg = str(e).lower()
            if "premium" in error_msg:
                logging.warning("Alpha Vantage: Premium endpoint detected, but basic connection should work")
                return True  # Connection is OK, just using wrong endpoint
            elif "api call frequency" in error_msg:
                logging.warning("Alpha Vantage connection test: Rate limited (this might be OK)")
                return True  # Rate limit doesn't mean connection is bad
            else:
                logging.error(f"Alpha Vantage connection test: FAILED - {e}")
                return False
    
    def get_stock_info(self, symbol):
        """Get basic stock information - simplified for free tier"""
        try:
            # For free tier, we can't use company overview endpoint
            # So we'll return basic info based on the symbol
            logging.info(f"Getting basic info for {symbol} (free tier)")
            
            return {
                'symbol': symbol,
                'name': symbol,  # We can't get company name with free tier
                'sector': 'Unknown',
                'market_cap': 0,
                'description': f'Stock data for {symbol}',
                'exchange': 'Unknown'
            }
                
        except Exception as e:
            logging.error(f"Error getting info for {symbol}: {e}")
            return {
                'symbol': symbol,
                'name': symbol,
                'sector': 'Unknown',
                'market_cap': 0,
                'description': f'Stock data for {symbol}',
                'exchange': 'Unknown'
            }
    
    def get_intraday_data(self, symbol, interval='15min', outputsize='compact'):
        """
        Get intraday data (may be limited on free tier)
        
        Args:
            symbol (str): Stock symbol
            interval (str): '1min', '5min', '15min', '30min', '60min'
            outputsize (str): 'compact' or 'full'
        """
        try:
            self._rate_limit()
            
            # Intraday might be limited on free tier
            data, metadata = self.ts.get_intraday(
                symbol=symbol, 
                interval=interval, 
                outputsize=outputsize
            )
            
            if not data.empty:
                # Rename columns similar to daily data
                data = data.rename(columns={
                    '1. open': 'open',
                    '2. high': 'high',
                    '3. low': 'low',
                    '4. close': 'close',
                    '5. volume': 'volume'
                })
                
                data = data.reset_index()
                data = data.rename(columns={'index': 'datetime'})
                
                return data
            else:
                return pd.DataFrame()
                
        except Exception as e:
            error_msg = str(e).lower()
            if "premium" in error_msg:
                logging.warning(f"Intraday data requires premium subscription for {symbol}")
            else:
                logging.error(f"Error getting intraday data for {symbol}: {e}")
            return pd.DataFrame()