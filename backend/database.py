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
        
        # Create tables
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            date DATE NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume INTEGER,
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
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        
        conn.commit()
        conn.close()
    
    def insert_stock_data(self, symbol, data_df):
        conn = sqlite3.connect(self.db_path)
        try:
            data_df_copy = data_df.copy()
            data_df_copy['symbol'] = symbol
            data_df_copy.reset_index(inplace=True)
            data_df_copy.to_sql('stock_data', conn, if_exists='append', index=False, method='ignore')
            conn.commit()
        except Exception as e:
            logging.error(f"Error inserting stock data: {e}")
        finally:
            conn.close()
    
    def get_stock_data(self, symbol, limit=None):
        conn = sqlite3.connect(self.db_path)
        query = "SELECT * FROM stock_data WHERE symbol = ? ORDER BY date DESC"
        if limit:
            query += f" LIMIT {limit}"
        
        df = pd.read_sql_query(query, conn, params=(symbol,))
        conn.close()
        return df
    
    def insert_prediction(self, symbol, prediction_date, predicted_price, model_name):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
        INSERT OR REPLACE INTO predictions 
        (symbol, prediction_date, predicted_price, model_name)
        VALUES (?, ?, ?, ?)
        ''', (symbol, prediction_date, predicted_price, model_name))
        
        conn.commit()
        conn.close()