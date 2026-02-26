import pandas as pd
import numpy as np
import requests
import time

# Constants
INTERVAL = '1h'
LIMIT = 100          # Đủ để tính RSI14 chính xác
RSI_PERIOD = 14
RSI_OVER_SOLD = 20

def get_historical_data(symbol, interval=INTERVAL, limit=LIMIT):
    url = f"https://fapi.binance.com/fapi/v1/klines?symbol={symbol}&interval={interval}&limit={limit}"
    response = requests.get(url)
    if response.status_code != 200:
        raise ValueError(f"API error {response.status_code} for {symbol}")
    
    data = response.json()
    if not data:
        raise ValueError(f"No data for {symbol}")
    
    df = pd.DataFrame(data, columns=[
        'timestamp', 'open', 'high', 'low', 'close', 'volume', 'close_time',
        'quote_asset_volume', 'number_of_trades', 'taker_buy_base_asset_volume',
        'taker_buy_quote_asset_volume', 'ignore'
    ])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df.set_index('timestamp', inplace=True)
    df = df[['open', 'high', 'low', 'close', 'volume']].astype(float)
    
    # Chuyển múi giờ sang Việt Nam (UTC+7)
    df.index = df.index.tz_localize('UTC').tz_convert('Asia/Bangkok')
    return df


def calculate_rsi(df, period=RSI_PERIOD):
    """
    Tính RSI(14) theo công thức Wilder chuẩn bằng pandas
    """
    delta = df['close'].diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)

    # Khởi tạo average bằng simple moving average cho period đầu
    avg_gain = gain.rolling(window=period, min_periods=period).mean()[:period]
    avg_loss = loss.rolling(window=period, min_periods=period).mean()[:period]

    # Tiếp tục với Wilder's EMA (com = period - 1)
    avg_gain = pd.concat([
        avg_gain,
        gain[period:].ewm(com=period-1, min_periods=period, adjust=False).mean()
    ])
    avg_loss = pd.concat([
        avg_loss,
        loss[period:].ewm(com=period-1, min_periods=period, adjust=False).mean()
    ])

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    df['rsi'] = rsi
    return df


def check_conditions(df):
    """
    Điều kiện DUY NHẤT: RSI(14) của nến hiện tại < 20
    """
    if len(df) < RSI_PERIOD + 5:  # Đảm bảo đủ dữ liệu tính RSI
        return False

    latest_rsi = df['rsi'].iloc[-1]
    
    if pd.isna(latest_rsi):
        return False
    
    return latest_rsi < RSI_OVER_SOLD


def get_binance_future_trading_pairs():
    url = "https://fapi.binance.com/fapi/v1/exchangeInfo"
    response = requests.get(url)
    data = response.json()
    symbols = [
        s['symbol'] for s in data['symbols']
        if s['contractType'] == 'PERPETUAL' and s['symbol'].endswith('USDT')
    ]
    return symbols


def main():
    symbols = get_binance_future_trading_pairs()
    print(f"Tổng số cặp perpetual USDT: {len(symbols)}")

    qualifying_pairs = []
    
    for i, symbol in enumerate(symbols, 1):
        try:
            df = get_historical_data(symbol)
            df = calculate_rsi(df, RSI_PERIOD)

            if check_conditions(df):
                rsi_value = df['rsi'].iloc[-1]
                qualifying_pairs.append(symbol)
                print(f"[{i:3d}/{len(symbols)}] → RSI < 20: {symbol} | RSI = {rsi_value:.2f}")

            time.sleep(0.18)  # Tránh rate limit

        except Exception as e:
            print(f"[{i:3d}] Lỗi {symbol}: {e}")

    print("\n" + "="*70)
    if qualifying_pairs:
        print("Các cặp có RSI(14) < 20 (quá bán mạnh) trên khung 1h:")
        for pair in sorted(qualifying_pairs):
            print(f"  • {pair}")
        print(f"\nTổng: {len(qualifying_pairs)} cặp")
    else:
        print("Hiện tại không có cặp nào RSI < 20.")


if __name__ == "__main__":
    main()