import anthropic
import json
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Any

class StockPredictionClaude:

    # Output limit per request (thinking + text). Requests are streamed, so a
    # high value is safe; the model writes only as much as it needs.
    MAX_TOKENS = 64000

    def __init__(self, api_key: str, model: str = None):
        """
        Claude client initialization with API-key
        
        Args:
            api_key (str): Anthropic API-key
            model (str): Claude model to use
        """
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model if model else "claude-opus-5-5"
    
    def get_stock_data(self, symbol: str, period: str = "1y") -> Dict[str, Any]:
        """
        Function to get historical stock data
        
        Args:
            symbol (str): Stock symbol (e.g., 'AAPL')
            period (str): Data period ('1d', '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y', '10y', 'ytd', 'max')
        
        Returns:
            Dict[str, Any]: Dictionary with historical data
        """
        try:
            stock = yf.Ticker(symbol)
            hist = stock.history(period=period)
            info = stock.info
            
            # Calculation of additional indicators
            hist['Daily_Return'] = hist['Close'].pct_change()
            hist['Volatility'] = hist['Daily_Return'].rolling(window=20).std()
            hist['SMA_20'] = hist['Close'].rolling(window=20).mean()
            hist['SMA_50'] = hist['Close'].rolling(window=50).mean()
            
            return {
                "symbol": symbol,
                "current_price": hist['Close'].iloc[-1],
                "historical_data": hist.tail(100).to_dict('records'),  # Last 100 days
                "company_info": {
                    "name": info.get('longName', 'N/A'),
                    "sector": info.get('sector', 'N/A'),
                    "industry": info.get('industry', 'N/A'),
                    "market_cap": info.get('marketCap', 'N/A'),
                    "pe_ratio": info.get('trailingPE', 'N/A'),
                    "beta": info.get('beta', 'N/A')
                },
                "statistics": {
                    "avg_volume": hist['Volume'].mean(),
                    "volatility": hist['Daily_Return'].std(),
                    "max_price_52w": hist['High'].max(),
                    "min_price_52w": hist['Low'].min()
                }
            }
        except Exception as e:
            return {"error": f"Error fetching data for {symbol}: {str(e)}"}
    
    def get_market_indicators(self) -> Dict[str, Any]:
        """
        Function to get general market indicators
        
        Returns:
            Dict[str, Any]: Dictionary with market indicators
        """
        try:
            # Major indices
            sp500 = yf.Ticker("^GSPC")
            nasdaq = yf.Ticker("^IXIC")
            vix = yf.Ticker("^VIX")
            
            sp500_data = sp500.history(period="5d")
            nasdaq_data = nasdaq.history(period="5d")
            vix_data = vix.history(period="5d")
            
            return {
                "sp500_current": sp500_data['Close'].iloc[-1],
                "sp500_change": ((sp500_data['Close'].iloc[-1] / sp500_data['Close'].iloc[-2]) - 1) * 100,
                "nasdaq_current": nasdaq_data['Close'].iloc[-1],
                "nasdaq_change": ((nasdaq_data['Close'].iloc[-1] / nasdaq_data['Close'].iloc[-2]) - 1) * 100,
                "vix_current": vix_data['Close'].iloc[-1],
                "market_sentiment": "High Volatility" if vix_data['Close'].iloc[-1] > 25 else "Normal Volatility"
            }
        except Exception as e:
            return {"error": f"Error fetching market data: {str(e)}"}
    
    def calculate_technical_indicators(self, symbol: str) -> Dict[str, Any]:
        """
        Function to calculate technical indicators
        
        Args:
            symbol (str): Stock symbol
        
        Returns:
            Dict[str, Any]: Dictionary with technical indicators
        """
        try:
            stock = yf.Ticker(symbol)
            hist = stock.history(period="6mo")
            
            # RSI
            delta = hist['Close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            
            # MACD
            exp1 = hist['Close'].ewm(span=12).mean()
            exp2 = hist['Close'].ewm(span=26).mean()
            macd = exp1 - exp2
            signal = macd.ewm(span=9).mean()
            
            # Bollinger Bands
            sma_20 = hist['Close'].rolling(window=20).mean()
            std_20 = hist['Close'].rolling(window=20).std()
            upper_band = sma_20 + (std_20 * 2)
            lower_band = sma_20 - (std_20 * 2)
            
            current_price = hist['Close'].iloc[-1]
            
            return {
                "rsi": rsi.iloc[-1],
                "macd": macd.iloc[-1],
                "macd_signal": signal.iloc[-1],
                "bollinger_upper": upper_band.iloc[-1],
                "bollinger_lower": lower_band.iloc[-1],
                "bollinger_position": (current_price - lower_band.iloc[-1]) / (upper_band.iloc[-1] - lower_band.iloc[-1]),
                "sma_20": sma_20.iloc[-1],
                "price_vs_sma20": ((current_price / sma_20.iloc[-1]) - 1) * 100
            }
        except Exception as e:
            return {"error": f"Error calculating technical indicators: {str(e)}"}
    
    def create_tools_definition(self) -> List[Dict]:
        """
        Creating custom tools definition for Claude
        
        Returns:
            List[Dict]: List of tools for Claude
        """
        return [
            {
                "name": "get_stock_data",
                "description": "Gets historical stock data, including prices, volumes, and company information",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "symbol": {
                            "type": "string",
                            "description": "Stock symbol (e.g., 'AAPL', 'GOOGL')"
                        },
                        "period": {
                            "type": "string",
                            "description": "Data period: '1d', '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y', '10y'",
                            "default": "1y"
                        }
                    },
                    "required": ["symbol"]
                }
            },
            {
                "name": "get_market_indicators",
                "description": "Gets general market indicators and indices",
                "input_schema": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            },
            {
                "name": "calculate_technical_indicators",
                "description": "Calculates technical indicators for a stock (RSI, MACD, Bollinger Bands)",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "symbol": {
                            "type": "string",
                            "description": "Stock symbol (e.g., 'AAPL', 'GOOGL')"
                        }
                    },
                    "required": ["symbol"]
                }
            }
        ]
    
    def execute_tool(self, tool_name: str, tool_input: Dict) -> Dict[str, Any]:
        """
        Executes the invoked Claude function
        
        Args:
            tool_name (str): Function name
            tool_input (Dict): Function parameters
        
        Returns:
            Dict[str, Any]: Result of the function execution
        """
        if tool_name == "get_stock_data":
            return self.get_stock_data(
                symbol=tool_input.get("symbol"),
                period=tool_input.get("period", "1y")
            )
        elif tool_name == "get_market_indicators":
            return self.get_market_indicators()
        elif tool_name == "calculate_technical_indicators":
            return self.calculate_technical_indicators(
                symbol=tool_input.get("symbol")
            )
        else:
            return {"error": f"Unknown function: {tool_name}"}
    
    def predict_stock_price(self, stock_symbol: str, prediction_days: int = 30) -> str:
        """
        Main function to predict stock price
        
        Args:
            stock_symbol (str): Stock symbol (e.g., 'AAPL', 'GOOGL')
            prediction_days (int): Number of days for the prediction
        
        Returns:
            str: Final response from Claude with the prediction
        """
        
        # First request to Claude to analyze the stock
        initial_prompt = f"""
        I need to analyze the stock {stock_symbol} and make a price prediction for the next {prediction_days} days.
        
        For this analysis, I need the following data:
        1. Historical stock price data and company information
        2. General market indicators
        3. Technical indicators for the stock
        """
        # Use the available tools to obtain this data, and then provide a detailed analysis and prediction.
        #"""
        
        tools = self.create_tools_definition()
        messages = [{"role": "user", "content": initial_prompt}]

        # First request to Claude
        response = self._create_message(tools, messages)
        messages.append({"role": "assistant", "content": response.content})

        # Processing tool calls
        while response.stop_reason == "tool_use":
            # All tool results for one assistant turn must go back in a single user message
            tool_results = []
            for content_block in response.content:
                if content_block.type == "tool_use":
                    tool_name = content_block.name
                    tool_input = content_block.input
                    tool_use_id = content_block.id
                    
                    print(f"Claude is calling the function: {tool_name} with parameters: {tool_input}")
                    
                    # Executing the function
                    tool_result = self.execute_tool(tool_name, tool_input)
                    
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tool_use_id,
                        "content": json.dumps(tool_result, default=str, ensure_ascii=False)
                    })

            messages.append({"role": "user", "content": tool_results})

            # Repeat request to Claude with the results
            response = self._create_message(tools, messages)
            messages.append({"role": "assistant", "content": response.content})

        # Returning the final response
        final_response = "".join(
            block.text for block in response.content if block.type == "text"
        )
        if not final_response.strip():
            raise RuntimeError(
                f"Claude returned no analysis text (stop_reason: {response.stop_reason})"
            )

        return final_response

    def _create_message(self, tools: List[Dict], messages: List[Dict]):
        """
        Sends one request to Claude and returns the complete response.

        Streams the response so a large max_tokens doesn't hit the SDK's
        timeout guard for long non-streaming requests. Raises if the response
        was cut off or declined, so an incomplete report is never saved as a
        successful one.
        """
        with self.client.messages.stream(
            model=self.model,
            # Thinking is always on for this model and counts toward max_tokens,
            # so a small limit can be used up before any report text is written.
            max_tokens=self.MAX_TOKENS,
            tools=tools,
            messages=messages,
        ) as stream:
            response = stream.get_final_message()

        if response.stop_reason == "max_tokens":
            raise RuntimeError(
                f"Claude's response was cut off at the {self.MAX_TOKENS}-token limit"
            )
        if response.stop_reason == "refusal":
            raise RuntimeError("Claude declined to complete this analysis")

        return response

def main():
    print("=== STOCK PRICE PREDICTION WITH CLAUDE ===")
    print()
    
    # Getting the API key
    # api_key = "..."
    api_key = input("Enter your Anthropic API key: ").strip()
    if not api_key:
        print("❌ API key cannot be empty!")
        return
    
    # Creating an instance of the class
    try:
        predictor = StockPredictionClaude(api_key)
        print("✅ Successfully connected to Claude!")
    except Exception as e:
        print(f"❌ Error connecting to Claude: {e}")
        return

    # Reading the list of tickers from the file
    stocks_file = "stocks.txt"
    try:
        with open(stocks_file, 'r', encoding='utf-8') as f:
            stock_symbols = [line.strip().upper() for line in f if line.strip()]
        
        if not stock_symbols:
            print(f"❌ The file {stocks_file} is empty or does not contain any tickers!")
            return
        
        print(f"✅ Loaded {len(stock_symbols)} tickers from the file {stocks_file}")
        print(f"📋 Tickers for analysis: {', '.join(stock_symbols)}")
        
    except FileNotFoundError:
        print(f"❌ The file {stocks_file} was not found!")
        print(f"💡 Create the file {stocks_file} in the program folder and add tickers (one per line)")
        print("Example file content:")
        print("AAPL")
        print("GOOGL")
        print("MSFT")
        return
    except Exception as e:
        print(f"❌ Error reading the file {stocks_file}: {e}")
        return
     
    # Getting the number of days for prediction
    print("\n" + "="*50)
    while True:
        try:
            prediction_days_input = input("Enter the number of days for prediction (default is 30): ").strip()
            if not prediction_days_input:
                prediction_days = 30
                break
            prediction_days = int(prediction_days_input)
            if prediction_days <= 0:
                print("❌ The number of days must be a positive integer!")
                continue
            if prediction_days > 365:
                print("⚠️  Warning: Prediction for more than 365 days may be less accurate.")
            break
        except ValueError:
            print("❌ Please enter an integer!")
    
    # Creating a folder for results
    import os
    from datetime import datetime
    
    results_dir = "predictions"
    if not os.path.exists(results_dir):
        os.makedirs(results_dir)
        print(f"📁 Created folder {results_dir} for saving results")
    
    # Analyzing each ticker
    print("\n" + "="*60)
    print(f"🚀 STARTING ANALYSIS OF {len(stock_symbols)} STOCKS")
    print("="*60)
    
    successful = 0
    failed = 0
    failed_stocks = []
    
    for i, stock_symbol in enumerate(stock_symbols, 1):
        print(f"\n[{i}/{len(stock_symbols)}] 🔄 Analyzing {stock_symbol}...")
        print(f"Prediction for {prediction_days} days. This may take a few minutes...")
        
        try:
            # Performing prediction
            result = predictor.predict_stock_price(stock_symbol, prediction_days)
            
            # Forming the filename with the current date and time
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{results_dir}/{stock_symbol}_{timestamp}.txt"
            
            # Saving the result to a file
            with open(filename, 'w', encoding='utf-8') as f:
                f.write("="*60 + "\n")
                f.write(f"PREDICTION FOR STOCK {stock_symbol}\n")
                f.write(f"Prediction range: {prediction_days} days\n")
                f.write(f"Analysis date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("="*60 + "\n\n")
                f.write(result)
                f.write("\n\n" + "="*60 + "\n")
                f.write("Generated using Claude API\n")
                f.write("="*60 + "\n")
            
            print(f"✅ {stock_symbol}: Analysis completed → {filename}")
            successful += 1
            
        except Exception as e:
            print(f"❌ {stock_symbol}: Error - {str(e)}")
            failed += 1
            failed_stocks.append(stock_symbol)
            
            # Saving error information
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            error_filename = f"{results_dir}/{stock_symbol}_{timestamp}_ERROR.txt"
            with open(error_filename, 'w', encoding='utf-8') as f:
                f.write(f"ERROR DURING ANALYSIS OF STOCK {stock_symbol}\n")
                f.write(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Error: {str(e)}\n")
    
    # Summary
    print("\n" + "="*60)
    print("📊 ANALYSIS SUMMARY")
    print("="*60)
    print(f"✅ Successfully analyzed: {successful} stocks")
    print(f"❌ Errors: {failed} stocks")
    if failed_stocks:
        print(f"Stocks with errors: {', '.join(failed_stocks)}")
    print(f"📁 Results saved in folder: {results_dir}/")
    print("="*60)
    
    print("\n👋 Analysis completed!")
    print("📧 For questions and suggestions, please contact the developer.")
 
if __name__ == "__main__":
    main()