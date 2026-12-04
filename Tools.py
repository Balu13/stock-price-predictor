import yfinance as yf
import pandas as pd
#from datetime import datetime, timedelta
from typing import Optional#, Union

def get_stock_ohlc(ticker: str, 
                   period: str = "1y", 
                   interval: str = "1d",
                   start_date: Optional[str] = None,
                   end_date: Optional[str] = None) -> pd.DataFrame:
    """
    Returns historical OHLC data for a stock from Yahoo Finance
    
    Parameters:
    -----------
    ticker : str
        Stock ticker (e.g., 'AAPL', 'GOOGL', 'MSFT')
    period : str, optional
        History period. Available options:
        '1d', '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y', '10y', 'ytd', 'max'
        Default is '1y'
    interval : str, optional
        Candle interval. Available options:
        '1m', '2m', '5m', '15m', '30m', '60m', '90m', '1h', '1d', '5d', '1wk', '1mo', '3mo'
        Default is '1d'
    start_date : str, optional
        Start date in 'YYYY-MM-DD' format (alternative to period)
    end_date : str, optional
        End date in 'YYYY-MM-DD' format (alternative to period)
    
    Returns:
    --------
    pd.DataFrame
        DataFrame with columns: Open, High, Low, Close, Volume, Adj Close
        Index - dates/times
    
    Raises:
    -------
    ValueError
        If the ticker is not found or the parameters are incorrect
    """
    
    try:
        # Create a ticker object
        stock = yf.Ticker(ticker)
        
        # Get data
        if start_date and end_date:
            # Use specific dates
            hist = stock.history(start=start_date, end=end_date, interval=interval)
        else:
            # Use period
            hist = stock.history(period=period, interval=interval)
        
        # Check if data was retrieved
        if hist.empty:
            raise ValueError(f"Failed to retrieve data for ticker '{ticker}'. "
                           f"Please check the ticker and parameters.")
        
        # Drop any NaN values
        hist = hist.dropna()
        
        # Round price data to 2 decimal places
        price_columns = ['Open', 'High', 'Low', 'Close', 'Adj Close']
        for col in price_columns:
            if col in hist.columns:
                hist[col] = hist[col].round(2)
        
        print(f"✓ Retrieved {len(hist)} candles for {ticker}")
        print(f"  Period: {hist.index[0].strftime('%Y-%m-%d')} - {hist.index[-1].strftime('%Y-%m-%d')}")
        print(f"  Interval: {interval}")
        
        return hist
        
    except Exception as e:
        raise ValueError(f"Error retrieving data: {str(e)}")

# Helper function to get ticker information
def get_ticker_info(ticker: str) -> dict:
    """
    Gets basic company information
    
    Parameters:
    -----------
    ticker : str
        Stock ticker
    
    Returns:
    --------
    dict
        Dictionary with company information
    """
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        
        return {
            'symbol': info.get('symbol', ticker),
            'longName': info.get('longName', 'N/A'),
            'sector': info.get('sector', 'N/A'),
            'industry': info.get('industry', 'N/A'),
            'marketCap': info.get('marketCap', 'N/A'),
            'currency': info.get('currency', 'USD')
        }
    except:
        return {'symbol': ticker, 'error': 'Information not available'}

# Usage examples
if __name__ == "__main__":
    
    # Example 1: Get daily candles for Apple for the last year
    print("=== Example 1: AAPL daily candles for the last year ===")
    try:
        aapl_data = get_stock_ohlc("AAPL", period="1y", interval="1d")
        print(f"Last 5 records:")
        print(aapl_data.tail())
        print()
    except ValueError as e:
        print(f"Error: {e}\n")
    
    # Example 2: Get hourly candles for Tesla for the last month
    print("=== Example 2: TSLA hourly candles for the last month ===")
    try:
        tsla_data = get_stock_ohlc("TSLA", period="1mo", interval="1h")
        print(f"First 5 records:")
        print(tsla_data.head())
        print()
    except ValueError as e:
        print(f"Error: {e}\n")
    
    # Example 3: Get data for a specific period
    print("=== Example 3: MSFT for a specific period ===")
    try:
        msft_data = get_stock_ohlc("MSFT", 
                                  start_date="2024-01-01", 
                                  end_date="2024-06-01", 
                                  interval="1d")
        print(f"Statistics for the period:")
        print(f"Maximum price: ${msft_data['High'].max():.2f}")
        print(f"Minimum price: ${msft_data['Low'].min():.2f}")
        print(f"Average volume: {msft_data['Volume'].mean():,.0f}")
        print()
    except ValueError as e:
        print(f"Error: {e}\n")
    
    # Example 4: Get company information
    print("=== Example 4: Get company information ===")
    info = get_ticker_info("AAPL")
    for key, value in info.items():
        print(f"{key}: {value}")