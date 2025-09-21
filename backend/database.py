# database.py
import sqlite3
import pandas as pd
from datetime import datetime
import logging

class Database:
    def __init__(self, db_path="stock_data.db"):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Create tables with updated schema for Alpha Vantage
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            date DATE NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            adj_close REAL,
            volume INTEGER,
            dividend REAL DEFAULT 0,
            split_coeff REAL DEFAULT 1,
            data_source TEXT DEFAULT 'Alpha Vantage',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(symbol, date)
        )
        ''')
        
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            prediction_date DATE NOT NULL,
            predicted_price REAL,
            actual_price REAL,
            model_name TEXT,
            data_source TEXT DEFAULT 'Alpha Vantage',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        
        # Create index for better performance
        cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_stock_symbol_date 
        ON stock_data(symbol, date DESC)
        ''')
        
        cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_predictions_symbol_date 
        ON predictions(symbol, prediction_date DESC)
        ''')
        
        conn.commit()
        conn.close()
    
    def insert_stock_data(self, symbol, data_df):
        """Insert stock data with better error handling for Alpha Vantage data"""
        conn = sqlite3.connect(self.db_path)
        try:
            data_df_copy = data_df.copy()
            data_df_copy['symbol'] = symbol
            data_df_copy['data_source'] = 'Alpha Vantage'
            
            # Ensure we have the date column properly set
            if 'date' not in data_df_copy.columns:
                data_df_copy.reset_index(inplace=True)
                if 'index' in data_df_copy.columns:
                    data_df_copy = data_df_copy.rename(columns={'index': 'date'})
            
            # Convert date to string format for consistency
            if 'date' in data_df_copy.columns:
                data_df_copy['date'] = pd.to_datetime(data_df_copy['date']).dt.strftime('%Y-%m-%d')
            
            # Ensure numeric columns are properly typed
            numeric_columns = ['open', 'high', 'low', 'close', 'adj_close', 'volume', 'dividend', 'split_coeff']
            for col in numeric_columns:
                if col in data_df_copy.columns:
                    data_df_copy[col] = pd.to_numeric(data_df_copy[col], errors='coerce')
            
            # Fill missing values with defaults
            data_df_copy['dividend'] = data_df_copy.get('dividend', 0).fillna(0)
            data_df_copy['split_coeff'] = data_df_copy.get('split_coeff', 1).fillna(1)
            
            # Insert data using INSERT OR REPLACE to handle duplicates
            for _, row in data_df_copy.iterrows():
                cursor = conn.cursor()
                cursor.execute('''
                INSERT OR REPLACE INTO stock_data 
                (symbol, date, open, high, low, close, adj_close, volume, dividend, split_coeff, data_source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    row['symbol'],
                    row['date'],
                    row.get('open'),
                    row.get('high'), 
                    row.get('low'),
                    row.get('close'),
                    row.get('adj_close', row.get('close')),  # Use close if adj_close not available
                    row.get('volume', 0),
                    row.get('dividend', 0),
                    row.get('split_coeff', 1),
                    row.get('data_source', 'Alpha Vantage')
                ))
            
            conn.commit()
            logging.info(f"Successfully inserted {len(data_df_copy)} records for {symbol}")
            
        except Exception as e:
            logging.error(f"Error inserting stock data for {symbol}: {e}")
            conn.rollback()
            raise
        finally:
            conn.close()
    
    def get_stock_data(self, symbol, limit=None, start_date=None, end_date=None):
        """Get stock data with improved filtering options"""
        conn = sqlite3.connect(self.db_path)
        
        query = "SELECT * FROM stock_data WHERE symbol = ?"
        params = [symbol]
        
        # Add date filtering if provided
        if start_date:
            query += " AND date >= ?"
            params.append(start_date)
        
        if end_date:
            query += " AND date <= ?"
            params.append(end_date)
        
        query += " ORDER BY date DESC"
        
        if limit:
            query += f" LIMIT {limit}"
        
        try:
            df = pd.read_sql_query(query, conn, params=params)
            return df
        except Exception as e:
            logging.error(f"Error retrieving stock data for {symbol}: {e}")
            return pd.DataFrame()
        finally:
            conn.close()
    
    def insert_prediction(self, symbol, prediction_date, predicted_price, model_name, data_source='Alpha Vantage'):
        """Insert prediction with data source tracking"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
            INSERT OR REPLACE INTO predictions 
            (symbol, prediction_date, predicted_price, model_name, data_source)
            VALUES (?, ?, ?, ?, ?)
            ''', (symbol, prediction_date, predicted_price, model_name, data_source))
            
            conn.commit()
            logging.info(f"Inserted prediction for {symbol}: {predicted_price}")
            
        except Exception as e:
            logging.error(f"Error inserting prediction for {symbol}: {e}")
            raise
        finally:
            conn.close()
    
    def get_predictions(self, symbol=None, limit=10):
        """Get predictions with optional symbol filtering"""
        conn = sqlite3.connect(self.db_path)
        
        if symbol:
            query = "SELECT * FROM predictions WHERE symbol = ? ORDER BY prediction_date DESC LIMIT ?"
            params = (symbol, limit)
        else:
            query = "SELECT * FROM predictions ORDER BY prediction_date DESC LIMIT ?"
            params = (limit,)
        
        try:
            df = pd.read_sql_query(query, conn, params=params)
            return df
        except Exception as e:
            logging.error(f"Error retrieving predictions: {e}")
            return pd.DataFrame()
        finally:
            conn.close()
    
    def get_database_stats(self):
        """Get statistics about the database contents"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            # Count total records
            cursor.execute("SELECT COUNT(*) FROM stock_data")
            total_records = cursor.fetchone()[0]
            
            # Count unique symbols
            cursor.execute("SELECT COUNT(DISTINCT symbol) FROM stock_data")
            unique_symbols = cursor.fetchone()[0]
            
            # Get date range
            cursor.execute("SELECT MIN(date), MAX(date) FROM stock_data")
            date_range = cursor.fetchone()
            
            # Count predictions
            cursor.execute("SELECT COUNT(*) FROM predictions")
            total_predictions = cursor.fetchone()[0]
            
            # Get most recent data by symbol
            cursor.execute("""
            SELECT symbol, MAX(date) as latest_date, COUNT(*) as records
            FROM stock_data 
            GROUP BY symbol 
            ORDER BY latest_date DESC 
            LIMIT 10
            """)
            recent_symbols = cursor.fetchall()
            
            return {
                "total_records": total_records,
                "unique_symbols": unique_symbols,
                "date_range": {
                    "earliest": date_range[0],
                    "latest": date_range[1]
                },
                "total_predictions": total_predictions,
                "recent_symbols": [
                    {"symbol": row[0], "latest_date": row[1], "records": row[2]}
                    for row in recent_symbols
                ]
            }
            
        except Exception as e:
            logging.error(f"Error getting database stats: {e}")
            return {}
        finally:
            conn.close()
    
    def cleanup_old_data(self, days_to_keep=365):
        """Remove old data to keep database size manageable"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cutoff_date = (datetime.now() - pd.Timedelta(days=days_to_keep)).strftime('%Y-%m-%d')
            
            cursor.execute("DELETE FROM stock_data WHERE date < ?", (cutoff_date,))
            deleted_records = cursor.rowcount
            
            cursor.execute("DELETE FROM predictions WHERE prediction_date < ?", (cutoff_date,))
            deleted_predictions = cursor.rowcount
            
            conn.commit()
            
            logging.info(f"Cleaned up {deleted_records} old stock records and {deleted_predictions} old predictions")
            return {"deleted_records": deleted_records, "deleted_predictions": deleted_predictions}
            
        except Exception as e:
            logging.error(f"Error cleaning up old data: {e}")
            conn.rollback()
            raise
        finally:
            conn.close()