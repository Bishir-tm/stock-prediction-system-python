import React, { useState, useEffect } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import {
  TrendingUp,
  TrendingDown,
  DollarSign,
  Calendar,
  BarChart3,
} from "lucide-react";

const API_BASE = "http://localhost:8000";

const StockPredictionDashboard = () => {
  const [selectedStock, setSelectedStock] = useState("AAPL");
  const [stockData, setStockData] = useState([]);
  const [prediction, setPrediction] = useState(null);
  const [popularStocks, setPopularStocks] = useState([]);
  const [loading, setLoading] = useState(false);
  const [predictionLoading, setPredictionLoading] = useState(false);

  // Fetch popular stocks on component mount
  useEffect(() => {
    fetchPopularStocks();
  }, []);

  // Fetch stock data when selected stock changes
  useEffect(() => {
    if (selectedStock) {
      fetchStockData(selectedStock);
    }
  }, [selectedStock]);

  const fetchPopularStocks = async () => {
    try {
      const response = await fetch(`${API_BASE}/popular-stocks`);
      const data = await response.json();
      setPopularStocks(data.stocks);
    } catch (error) {
      console.error("Error fetching popular stocks:", error);
    }
  };

  const fetchStockData = async (symbol) => {
    setLoading(true);
    try {
      const response = await fetch(
        `${API_BASE}/stock/${symbol}/data?limit=100`
      );
      if (!response.ok) throw new Error("Failed to fetch stock data");

      const data = await response.json();

      // Format data for chart
      const formattedData = data.data.map((item) => ({
        date: new Date(item.date).toLocaleDateString(),
        price: item.close,
        open: item.open,
        high: item.high,
        low: item.low,
        volume: item.volume,
      }));

      setStockData(formattedData);
    } catch (error) {
      console.error("Error fetching stock data:", error);
      alert("Error fetching stock data. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const makePrediction = async () => {
    setPredictionLoading(true);
    try {
      const response = await fetch(`${API_BASE}/predict`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          symbol: selectedStock,
          days_ahead: 1,
        }),
      });

      if (!response.ok) throw new Error("Failed to make prediction");

      const data = await response.json();
      setPrediction(data);
    } catch (error) {
      console.error("Error making prediction:", error);
      alert("Error making prediction. Please try again.");
    } finally {
      setPredictionLoading(false);
    }
  };

  const currentPrice =
    stockData.length > 0 ? stockData[stockData.length - 1].price : 0;
  const previousPrice =
    stockData.length > 1 ? stockData[stockData.length - 2].price : 0;
  const priceChange = currentPrice - previousPrice;
  const priceChangePercent =
    previousPrice !== 0 ? (priceChange / previousPrice) * 100 : 0;

  return (
    <div className="min-h-screen bg-gray-50 p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-4xl font-bold text-gray-900 mb-2">
            Stock Prediction Dashboard
          </h1>
          <p className="text-gray-600">
            AI-powered stock price predictions using machine learning
          </p>
        </div>

        {/* Stock Selection */}
        <div className="mb-6">
          <label className="block text-sm font-medium text-gray-700 mb-2">
            Select Stock Symbol
          </label>
          <select
            value={selectedStock}
            onChange={(e) => setSelectedStock(e.target.value)}
            className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          >
            {popularStocks.map((stock) => (
              <option key={stock.symbol} value={stock.symbol}>
                {stock.symbol} - {stock.name}
              </option>
            ))}
          </select>
        </div>

        {/* Stock Info Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
          <div className="bg-white p-6 rounded-lg shadow-md">
            <div className="flex items-center">
              <DollarSign className="h-8 w-8 text-green-500" />
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-500">
                  Current Price
                </p>
                <p className="text-2xl font-bold text-gray-900">
                  ${currentPrice.toFixed(2)}
                </p>
              </div>
            </div>
          </div>

          <div className="bg-white p-6 rounded-lg shadow-md">
            <div className="flex items-center">
              {priceChange >= 0 ? (
                <TrendingUp className="h-8 w-8 text-green-500" />
              ) : (
                <TrendingDown className="h-8 w-8 text-red-500" />
              )}
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-500">
                  Daily Change
                </p>
                <p
                  className={`text-2xl font-bold ${
                    priceChange >= 0 ? "text-green-600" : "text-red-600"
                  }`}
                >
                  {priceChange >= 0 ? "+" : ""}${priceChange.toFixed(2)}
                </p>
              </div>
            </div>
          </div>

          <div className="bg-white p-6 rounded-lg shadow-md">
            <div className="flex items-center">
              <BarChart3 className="h-8 w-8 text-blue-500" />
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-500">Change %</p>
                <p
                  className={`text-2xl font-bold ${
                    priceChangePercent >= 0 ? "text-green-600" : "text-red-600"
                  }`}
                >
                  {priceChangePercent >= 0 ? "+" : ""}
                  {priceChangePercent.toFixed(2)}%
                </p>
              </div>
            </div>
          </div>

          <div className="bg-white p-6 rounded-lg shadow-md">
            <div className="flex items-center">
              <Calendar className="h-8 w-8 text-purple-500" />
              <div className="ml-4">
                <p className="text-sm font-medium text-gray-500">
                  Last Updated
                </p>
                <p className="text-lg font-bold text-gray-900">
                  {stockData.length > 0
                    ? stockData[stockData.length - 1].date
                    : "N/A"}
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Chart and Prediction */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Stock Chart */}
          <div className="lg:col-span-2 bg-white p-6 rounded-lg shadow-md">
            <h2 className="text-xl font-semibold text-gray-900 mb-4">
              {selectedStock} Price Chart (Last 100 Days)
            </h2>

            {loading ? (
              <div className="flex items-center justify-center h-64">
                <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-blue-500"></div>
              </div>
            ) : (
              <ResponsiveContainer width="100%" height={400}>
                <LineChart data={stockData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    dataKey="date"
                    tick={{ fontSize: 12 }}
                    interval="preserveStartEnd"
                  />
                  <YAxis
                    domain={["dataMin - 5", "dataMax + 5"]}
                    tick={{ fontSize: 12 }}
                  />
                  <Tooltip
                    formatter={(value, name) => [`$${value.toFixed(2)}`, name]}
                    labelStyle={{ color: "#374151" }}
                  />
                  <Legend />
                  <Line
                    type="monotone"
                    dataKey="price"
                    stroke="#3b82f6"
                    strokeWidth={2}
                    name="Close Price"
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>

          {/* Prediction Panel */}
          <div className="bg-white p-6 rounded-lg shadow-md">
            <h2 className="text-xl font-semibold text-gray-900 mb-4">
              AI Prediction
            </h2>

            <button
              onClick={makePrediction}
              disabled={predictionLoading || loading}
              className="w-full bg-blue-500 hover:bg-blue-700 disabled:bg-gray-400 text-white font-bold py-3 px-4 rounded-lg mb-4 transition duration-200"
            >
              {predictionLoading ? "Predicting..." : "Predict Next Day Price"}
            </button>

            {prediction && (
              <div className="space-y-4">
                <div className="bg-gray-50 p-4 rounded-lg">
                  <h3 className="font-semibold text-gray-700 mb-2">
                    Prediction Results
                  </h3>

                  <div className="space-y-2">
                    <div className="flex justify-between">
                      <span className="text-sm text-gray-600">
                        Predicted Price:
                      </span>
                      <span className="font-bold text-blue-600">
                        ${prediction.prediction.predicted_price.toFixed(2)}
                      </span>
                    </div>

                    <div className="flex justify-between">
                      <span className="text-sm text-gray-600">
                        Current Price:
                      </span>
                      <span className="font-semibold">
                        ${prediction.prediction.current_price.toFixed(2)}
                      </span>
                    </div>

                    <div className="flex justify-between">
                      <span className="text-sm text-gray-600">
                        Expected Change:
                      </span>
                      <span
                        className={`font-bold ${
                          prediction.prediction.prediction_change >= 0
                            ? "text-green-600"
                            : "text-red-600"
                        }`}
                      >
                        {prediction.prediction.prediction_change >= 0
                          ? "+"
                          : ""}
                        {prediction.prediction.prediction_change.toFixed(2)}%
                      </span>
                    </div>

                    <div className="flex justify-between">
                      <span className="text-sm text-gray-600">Model Used:</span>
                      <span className="font-semibold text-purple-600">
                        {prediction.prediction.model_used
                          .replace("_", " ")
                          .toUpperCase()}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="text-xs text-gray-500">
                  <p>
                    ⚠️ This is for educational purposes only. Not financial
                    advice.
                  </p>
                  <p>
                    Generated: {new Date(prediction.timestamp).toLocaleString()}
                  </p>
                </div>
              </div>
            )}

            {!prediction && !predictionLoading && (
              <div className="text-gray-500 text-sm text-center">
                <p>
                  Click the button above to generate an AI prediction for the
                  next trading day.
                </p>
                <br />
                <p className="text-xs">
                  Our ML models use technical indicators, price patterns, and
                  volume data to make predictions.
                </p>
              </div>
            )}
          </div>
        </div>

        {/* Footer */}
        <div className="mt-12 text-center text-gray-500">
          <p className="text-sm">
            Stock Prediction System v1.0 | Built with React, FastAPI, and
            Machine Learning
          </p>
          <p className="text-xs mt-2">
            ⚠️ This system is for educational and research purposes only. Not
            intended for actual trading decisions.
          </p>
        </div>
      </div>
    </div>
  );
};

export default StockPredictionDashboard;
