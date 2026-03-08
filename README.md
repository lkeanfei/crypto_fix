# CryptoFIX

Production-grade FIX protocol clients for cryptocurrency exchange connectivity.

CryptoFIX provides unified, well-tested implementations of the Financial Information eXchange (FIX) protocol for major cryptocurrency exchanges. Built for algorithmic trading, market making, and exchange connectivity projects.

## Supported Exchanges

| Exchange | FIX Version | Market Data | Order Entry | Drop Copy | Auth Method |
|----------|-------------|-------------|-------------|-----------|-------------|
| **Binance** | FIX 4.4 | L2 Depth (100ms) | Full | Yes | Ed25519 |
| **Coinbase** | FIX 5.0 SP2 | L3 Order-by-Order | Full | Yes | HMAC-SHA256 |

## Features

- **Multi-Exchange Support**: Consistent API across Binance and Coinbase
- **Order Book Reconstruction**: Efficient local order book from incremental updates
- **L3 Market Data**: Full order-by-order feed support (Coinbase)
- **Order Management**: Market, limit, stop, stop-limit orders with modification
- **Execution Monitoring**: Drop copy sessions for trade reconciliation
- **Production Ready**: Proper error handling, logging, and session management

## Installation

```bash
git clone https://github.com/yourusername/cryptofix.git
cd cryptofix
pip install -r requirements.txt
```

### Requirements

- Python 3.9+
- QuickFIX library
- For Binance: stunnel (TLS proxy)
- For Coinbase: QuickFIX with SSL support

## Quick Start

### Binance

```bash
# 1. Generate Ed25519 keys
python -m binance.main generate-keys

# 2. Register public key at testnet.binance.vision

# 3. Start stunnel
stunnel binance/config/stunnel.conf

# 4. Subscribe to market data
python -m binance.main market-data \
    --api-key YOUR_API_KEY \
    --private-key keys/private_key.pem \
    --symbols BTCUSDT,ETHUSDT
```

### Coinbase

```bash
# 1. Create credentials file
python -m coinbase.main create-credentials

# 2. Edit keys/coinbase_credentials.json with your API credentials

# 3. Subscribe to market data (native SSL, no stunnel needed)
python -m coinbase.main market-data \
    --credentials keys/coinbase_credentials.json \
    --symbols BTC-USD,ETH-USD \
    --l3
```

## Architecture

```
cryptofix/
├── binance/                 # Binance FIX 4.4 Client
│   ├── auth/                # Ed25519 authentication
│   ├── config/              # QuickFIX & stunnel configs
│   ├── models/              # Order, OrderBook, ExecutionReport
│   ├── sessions/            # OE, MD, DC session handlers
│   └── utils/               # Message builders
│
├── coinbase/                # Coinbase FIX 5.0 Client
│   ├── auth/                # HMAC-SHA256 authentication
│   ├── config/              # QuickFIX configs (SSL enabled)
│   ├── models/              # Order, L3OrderBook, ExecutionReport
│   ├── sessions/            # OE, MD, DC session handlers
│   └── utils/               # Message builders
│
├── tests/                   # Test suite
├── keys/                    # API keys (gitignored)
├── logs/                    # FIX session logs
└── store/                   # QuickFIX message store
```

## API Usage

### Order Book Streaming

```python
from binance.main import BinanceFixClient
from binance.models import OrderBook

def on_update(symbol: str, book: OrderBook):
    print(f"{symbol}: bid={book.best_bid()} ask={book.best_ask()} spread={book.spread_bps():.1f}bps")

client = BinanceFixClient(
    api_key="YOUR_API_KEY",
    private_key_path="keys/private_key.pem",
)
client.start_market_data(auto_subscribe=["BTCUSDT"], on_book_update=on_update)
client.run()
```

### Order Placement

```python
from coinbase.main import CoinbaseFixClient
from coinbase.auth import load_credentials
from coinbase.utils import Side, TimeInForce

credentials = load_credentials("keys/coinbase_credentials.json")
client = CoinbaseFixClient(credentials=credentials)
oe = client.start_order_entry()

# Wait for logon
import time
while not oe.is_logged_in:
    time.sleep(0.5)

# Place limit order
cl_ord_id = oe.place_limit_order(
    symbol="BTC-USD",
    side=Side.BUY,
    quantity=0.001,
    price=50000.0,
    time_in_force=TimeInForce.GOOD_TILL_CANCEL,
)

# Cancel order
oe.cancel_order(symbol="BTC-USD", orig_cl_ord_id=cl_ord_id)
```

### Order Book Analytics

```python
from binance.models import OrderBook

book = OrderBook("BTCUSDT")

# After receiving updates...
print(f"Mid price: {book.mid_price()}")
print(f"Spread: {book.spread_bps():.2f} bps")
print(f"Imbalance: {book.imbalance():.2%}")
print(f"VWAP to buy 1 BTC: {book.vwap_ask(1.0)}")
print(f"Top 5 bids: {book.top_bids(5)}")
```

## Exchange Comparison

### Authentication

| Exchange | Method | Setup |
|----------|--------|-------|
| Binance | Ed25519 signature | Generate key pair, register public key |
| Coinbase | HMAC-SHA256 | API key + secret + passphrase |

### Connectivity

| Exchange | TLS | Endpoint Format |
|----------|-----|-----------------|
| Binance | stunnel proxy required | `fix-oe.binance.com:9000` |
| Coinbase | Native SSL | `tcp+ssl://fix-ord.exchange.coinbase.com:6121` |

### Market Data

| Exchange | Book Type | Update Frequency |
|----------|-----------|------------------|
| Binance | L2 (price-aggregated) | 100ms or top-of-book |
| Coinbase | L3 (order-by-order) | Real-time |

## Testnet Endpoints

### Binance Testnet
```
fix-oe.testnet.binance.vision:9000   # Order Entry
fix-md.testnet.binance.vision:9000   # Market Data
fix-dc.testnet.binance.vision:9000   # Drop Copy
```

### Coinbase Sandbox
```
tcp+ssl://fix-ord.sandbox.exchange.coinbase.com:6121   # Order Entry
tcp+ssl://fix-md.sandbox.exchange.coinbase.com:6121    # Market Data
tcp+ssl://fix-dc.sandbox.exchange.coinbase.com:6122    # Drop Copy
```

## Rate Limits

### Binance
| Session | Limit |
|---------|-------|
| Order Entry | 10,000 messages / 10 seconds |
| Market Data | 2,000 messages / 60 seconds |
| Drop Copy | 60 messages / 60 seconds |

### Coinbase
- No rate limits on market data connections
- Order entry limits apply per API key

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run exchange-specific tests
pytest tests/test_auth.py -v           # Binance auth
pytest tests/test_coinbase_auth.py -v  # Coinbase auth
pytest tests/test_order_book.py -v     # Order book logic
```

## Directory Setup

Before running, create the required directories:

```bash
# Binance
mkdir -p logs/oe logs/md logs/dc store/oe store/md store/dc keys

# Coinbase
mkdir -p logs/coinbase/oe logs/coinbase/md logs/coinbase/dc
mkdir -p store/coinbase/oe store/coinbase/md store/coinbase/dc
```

## Configuration

### Binance stunnel Setup

Edit `binance/config/stunnel.conf` for your environment:

```ini
[binance-fix-oe-testnet]
client = yes
accept = 127.0.0.1:9000
connect = fix-oe.testnet.binance.vision:9000
```

### Coinbase Credentials

Create `keys/coinbase_credentials.json`:

```json
{
    "api_key": "your-api-key",
    "api_secret": "your-base64-secret",
    "passphrase": "your-passphrase"
}
```

## Troubleshooting

### Binance Connection Issues
1. Verify stunnel is running: `ps aux | grep stunnel`
2. Check API key has `FIX_API` permission
3. Confirm Ed25519 public key is registered
4. Verify signature: `python -m binance.auth.signature`

### Coinbase Connection Issues
1. Verify credentials file exists and is valid JSON
2. Check API key permissions on Coinbase
3. Ensure SendingTime is within 5 seconds of server time
4. Review logs in `logs/coinbase/` directory

### Common FIX Errors
- **Reject (35=3)**: Check `Text (58)` field for reason
- **Logout (35=5)**: Session terminated, check heartbeat settings
- **BusinessReject (35=j)**: Invalid request, check message format

## References

### Documentation
- [Binance FIX API](https://developers.binance.com/docs/binance-spot-api-docs/fix-api)
- [Coinbase FIX API](https://docs.cdp.coinbase.com/exchange/fix-api)
- [FIX Protocol Specification](https://www.fixtrading.org/standards/)
- [QuickFIX Documentation](https://quickfixengine.org/c/documentation/)

### Testnet Registration
- [Binance Testnet](https://testnet.binance.vision/)
- [Coinbase Sandbox](https://public.sandbox.exchange.coinbase.com/)

## License

MIT

## Contributing

Contributions welcome! Please read the contributing guidelines and submit pull requests for any enhancements.

## Disclaimer

This software is for educational and research purposes. Use at your own risk. Always test thoroughly on testnets before production use. The authors are not responsible for any financial losses incurred through the use of this software.
