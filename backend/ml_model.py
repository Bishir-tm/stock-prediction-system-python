# ml_model.py
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_squared_error, mean_absolute_error
from sklearn.preprocessing import StandardScaler
import xgboost as xgb
import logging
from datetime import datetime, timedelta

class StockPredictor:
    def __init__(self):
        self.models = {
            'random_forest': RandomForestRegressor(n_estimators=100, random_state=42),
            'xgboost': xgb.XGBRegressor(n_estimators=100, random_state=42),
            'linear_regression': LinearRegression()
        }
        self.scaler = StandardScaler()
        self.best_model_name = None
        self.best_model = None
    
    def create_features(self, data):
        """Create technical indicators and features"""
        df = data.copy()
        
        # Price-based features
        df['price_change'] = df['close'].pct_change()
        df['price_change_2d'] = df['close'].pct_change(2)
        df['price_change_5d'] = df['close'].pct_change(5)
        
        # Moving averages
        df['ma_5'] = df['close'].rolling(window=5).mean()
        df['ma_10'] = df['close'].rolling(window=10).mean()
        df['ma_20'] = df['close'].rolling(window=20).mean()
        df['ma_50'] = df['close'].rolling(window=50).mean()
        
        # Technical indicators
        df['rsi'] = self.calculate_rsi(df['close'])
        df['volatility'] = df['close'].rolling(window=20).std()
        
        # Price position relative to moving averages
        df['price_vs_ma20'] = df['close'] / df['ma_20'] - 1
        df['price_vs_ma50'] = df['close'] / df['ma_50'] - 1
        
        # Volume features
        df['volume_ma'] = df['volume'].rolling(window=20).mean()
        df['volume_ratio'] = df['volume'] / df['volume_ma']
        
        # High-Low features
        df['high_low_pct'] = (df['high'] - df['low']) / df['close']
        
        return df
    
    def calculate_rsi(self, prices, window=14):
        """Calculate Relative Strength Index"""
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def prepare_data(self, data):
        """Prepare data for training"""
        df = self.create_features(data)
        
        # Feature columns
        feature_cols = [
            'price_change', 'price_change_2d', 'price_change_5d',
            'ma_5', 'ma_10', 'ma_20', 'ma_50',
            'rsi', 'volatility', 'price_vs_ma20', 'price_vs_ma50',
            'volume_ratio', 'high_low_pct'
        ]
        
        # Remove rows with NaN values
        df = df.dropna()
        
        if len(df) < 50:
            raise ValueError("Not enough data for training after feature engineering")
        
        # Prepare features and target
        X = df[feature_cols].values
        y = df['close'].shift(-1).values[:-1]  # Next day's closing price
        X = X[:-1]  # Remove last row to match y
        
        return X, y, feature_cols
    
    def train_models(self, data):
        """Train all models and select the best one"""
        try:
            X, y, feature_cols = self.prepare_data(data)
            
            # Scale features
            X_scaled = self.scaler.fit_transform(X)
            
            # Split data (80% train, 20% test)
            split_idx = int(len(X_scaled) * 0.8)
            X_train, X_test = X_scaled[:split_idx], X_scaled[split_idx:]
            y_train, y_test = y[:split_idx], y[split_idx:]
            
            best_score = float('inf')
            
            # Train and evaluate each model
            for name, model in self.models.items():
                try:
                    model.fit(X_train, y_train)
                    y_pred = model.predict(X_test)
                    mse = mean_squared_error(y_test, y_pred)
                    
                    if mse < best_score:
                        best_score = mse
                        self.best_model_name = name
                        self.best_model = model
                        
                    logging.info(f"{name} - MSE: {mse:.4f}, MAE: {mean_absolute_error(y_test, y_pred):.4f}")
                except Exception as e:
                    logging.error(f"Error training {name}: {e}")
            
            return self.best_model_name, best_score
            
        except Exception as e:
            logging.error(f"Error in model training: {e}")
            raise
    
    def predict(self, data, days_ahead=1):
        """Make predictions for the next few days"""
        if self.best_model is None:
            raise ValueError("No trained model available")
        
        try:
            # Get latest features
            df = self.create_features(data)
            feature_cols = [
                'price_change', 'price_change_2d', 'price_change_5d',
                'ma_5', 'ma_10', 'ma_20', 'ma_50',
                'rsi', 'volatility', 'price_vs_ma20', 'price_vs_ma50',
                'volume_ratio', 'high_low_pct'
            ]
            
            # Get the latest row with all features
            latest_features = df[feature_cols].iloc[-1:].values
            
            if np.isnan(latest_features).any():
                raise ValueError("Latest features contain NaN values")
            
            # Scale features
            latest_features_scaled = self.scaler.transform(latest_features)
            
            # Make prediction
            prediction = self.best_model.predict(latest_features_scaled)[0]
            
            return {
                'predicted_price': float(prediction),
                'model_used': self.best_model_name,
                'current_price': float(data['close'].iloc[-1]),
                'prediction_change': float((prediction / data['close'].iloc[-1] - 1) * 100)
            }
            
        except Exception as e:
            logging.error(f"Error making prediction: {e}")
            raise
