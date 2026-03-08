"""
Coinbase FIX Client Main Entry Point.

Provides session management and orchestration for Order Entry,
Market Data, and Drop Copy FIX 5.0 sessions.
"""

import argparse
import logging
import signal
import sys
import time
from pathlib import Path
from typing import Optional

import quickfix as fix

from coinbase.auth import CoinbaseCredentials, load_credentials, save_credentials
from coinbase.sessions import (
    OrderEntryApplication,
    MarketDataApplication,
    DropCopyApplication,
)
from coinbase.models import OrderBook, L3OrderBook, ExecutionReport
from coinbase.utils.message_builder import Side, TimeInForce


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class CoinbaseFixClient:
    """
    High-level client for managing Coinbase FIX sessions.
    
    Manages Order Entry, Market Data, and Drop Copy sessions with
    a unified interface.
    """
    
    def __init__(
        self,
        credentials: CoinbaseCredentials,
        config_dir: str = "coinbase/config",
    ):
        """
        Initialize the Coinbase FIX Client.
        
        Args:
            credentials: Coinbase API credentials
            config_dir: Directory containing QuickFIX config files
        """
        self.credentials = credentials
        self.config_dir = Path(config_dir)
        
        self._oe_app: Optional[OrderEntryApplication] = None
        self._md_app: Optional[MarketDataApplication] = None
        self._dc_app: Optional[DropCopyApplication] = None
        
        self._oe_initiator: Optional[fix.SocketInitiator] = None
        self._md_initiator: Optional[fix.SocketInitiator] = None
        self._dc_initiator: Optional[fix.SocketInitiator] = None
        
        self._running = False
    
    def start_order_entry(
        self,
        on_execution: Optional[callable] = None,
    ) -> OrderEntryApplication:
        """
        Start an Order Entry session.
        
        Args:
            on_execution: Callback for execution reports
            
        Returns:
            OrderEntryApplication instance
        """
        config_path = self.config_dir / "fix_oe.cfg"
        
        self._oe_app = OrderEntryApplication(
            credentials=self.credentials,
            on_execution=on_execution,
        )
        
        settings = fix.SessionSettings(str(config_path))
        store_factory = fix.FileStoreFactory(settings)
        log_factory = fix.FileLogFactory(settings)
        
        self._oe_initiator = fix.SSLSocketInitiator(
            self._oe_app, store_factory, settings, log_factory
        )
        self._oe_initiator.start()
        
        logger.info("Coinbase Order Entry session started")
        return self._oe_app
    
    def start_market_data(
        self,
        auto_subscribe: Optional[list] = None,
        on_l2_update: Optional[callable] = None,
        on_book_update: Optional[callable] = None,
        use_l3: bool = True,
    ) -> MarketDataApplication:
        """
        Start a Market Data session.
        
        Args:
            auto_subscribe: Symbols to auto-subscribe on logon
            on_l2_update: Callback when L2 book updates
            on_book_update: Callback when L3 book updates
            use_l3: Whether to maintain L3 order book
            
        Returns:
            MarketDataApplication instance
        """
        config_path = self.config_dir / "fix_md.cfg"
        
        self._md_app = MarketDataApplication(
            credentials=self.credentials,
            auto_subscribe=auto_subscribe or [],
            on_l2_update=on_l2_update,
            on_book_update=on_book_update,
            use_l3=use_l3,
        )
        
        settings = fix.SessionSettings(str(config_path))
        store_factory = fix.FileStoreFactory(settings)
        log_factory = fix.FileLogFactory(settings)
        
        self._md_initiator = fix.SSLSocketInitiator(
            self._md_app, store_factory, settings, log_factory
        )
        self._md_initiator.start()
        
        logger.info("Coinbase Market Data session started")
        return self._md_app
    
    def start_drop_copy(
        self,
        on_execution: Optional[callable] = None,
    ) -> DropCopyApplication:
        """
        Start a Drop Copy session.
        
        Args:
            on_execution: Callback for execution reports
            
        Returns:
            DropCopyApplication instance
        """
        config_path = self.config_dir / "fix_dc.cfg"
        
        self._dc_app = DropCopyApplication(
            credentials=self.credentials,
            on_execution=on_execution,
        )
        
        settings = fix.SessionSettings(str(config_path))
        store_factory = fix.FileStoreFactory(settings)
        log_factory = fix.FileLogFactory(settings)
        
        self._dc_initiator = fix.SSLSocketInitiator(
            self._dc_app, store_factory, settings, log_factory
        )
        self._dc_initiator.start()
        
        logger.info("Coinbase Drop Copy session started")
        return self._dc_app
    
    def stop_all(self) -> None:
        """Stop all active sessions."""
        if self._oe_initiator:
            self._oe_initiator.stop()
            logger.info("Coinbase Order Entry session stopped")
        
        if self._md_initiator:
            self._md_initiator.stop()
            logger.info("Coinbase Market Data session stopped")
        
        if self._dc_initiator:
            self._dc_initiator.stop()
            logger.info("Coinbase Drop Copy session stopped")
        
        self._running = False
    
    def run(self) -> None:
        """Run the client until interrupted."""
        self._running = True
        
        def signal_handler(signum, frame):
            logger.info("Received shutdown signal")
            self._running = False
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        while self._running:
            try:
                time.sleep(1)
            except KeyboardInterrupt:
                break
        
        self.stop_all()


def create_credentials_command(args):
    """Create a credentials file template."""
    creds = CoinbaseCredentials(
        api_key=args.api_key or "YOUR_API_KEY",
        api_secret=args.api_secret or "YOUR_BASE64_SECRET",
        passphrase=args.passphrase or "YOUR_PASSPHRASE",
    )
    
    save_credentials(creds, args.output)
    
    print(f"Created credentials file: {args.output}")
    print()
    print("Edit the file with your actual Coinbase API credentials:")
    print("  api_key: Your API key")
    print("  api_secret: Your base64-encoded secret")
    print("  passphrase: Your passphrase")
    print()
    print("Get credentials from:")
    print("  Sandbox: https://public.sandbox.exchange.coinbase.com/")
    print("  Production: https://exchange.coinbase.com/")
    
    return 0


def market_data_demo(args):
    """Demo: Subscribe to market data and print order book updates."""
    credentials = load_credentials(args.credentials)
    
    def on_l2_update(symbol: str, book: OrderBook):
        bid = book.best_bid()
        ask = book.best_ask()
        if bid and ask:
            spread = book.spread()
            print(
                f"{symbol}: bid={bid.price:.2f} ({bid.size:.4f}) | "
                f"ask={ask.price:.2f} ({ask.size:.4f}) | "
                f"spread={spread:.2f}"
            )
    
    client = CoinbaseFixClient(credentials=credentials)
    
    md_app = client.start_market_data(
        auto_subscribe=args.symbols.split(","),
        on_l2_update=on_l2_update,
        use_l3=args.l3,
    )
    
    print(f"Subscribing to: {args.symbols}")
    print("Press Ctrl+C to stop")
    
    client.run()
    return 0


def order_entry_demo(args):
    """Demo: Place a test order."""
    credentials = load_credentials(args.credentials)
    
    def on_execution(report: ExecutionReport):
        print(
            f"Execution: {report.symbol} {report.exec_type.name} "
            f"{report.ord_status.name} "
            f"qty={report.cum_qty}/{report.order_qty} @ {report.avg_px}"
        )
    
    client = CoinbaseFixClient(credentials=credentials)
    
    oe_app = client.start_order_entry(on_execution=on_execution)
    
    print("Waiting for logon...")
    while not oe_app.is_logged_in:
        time.sleep(0.5)
    
    print(f"Placing {args.side} limit order: {args.symbol} qty={args.quantity} @ {args.price}")
    
    side = Side.BUY if args.side.upper() == "BUY" else Side.SELL
    cl_ord_id = oe_app.place_limit_order(
        symbol=args.symbol,
        side=side,
        quantity=float(args.quantity),
        price=float(args.price),
        time_in_force=TimeInForce.GOOD_TILL_CANCEL,
    )
    
    if cl_ord_id:
        print(f"Order placed: {cl_ord_id}")
    else:
        print("Failed to place order")
    
    print("Press Ctrl+C to stop")
    client.run()
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Coinbase FIX 5.0 Client",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    creds_parser = subparsers.add_parser(
        "create-credentials",
        help="Create a credentials file template",
    )
    creds_parser.add_argument(
        "--output",
        default="keys/coinbase_credentials.json",
        help="Output path (default: keys/coinbase_credentials.json)",
    )
    creds_parser.add_argument("--api-key", help="API key")
    creds_parser.add_argument("--api-secret", help="Base64-encoded secret")
    creds_parser.add_argument("--passphrase", help="Passphrase")
    creds_parser.set_defaults(func=create_credentials_command)
    
    md_parser = subparsers.add_parser(
        "market-data",
        help="Subscribe to market data",
    )
    md_parser.add_argument(
        "--credentials",
        default="keys/coinbase_credentials.json",
        help="Path to credentials file",
    )
    md_parser.add_argument(
        "--symbols",
        default="BTC-USD",
        help="Comma-separated product IDs (default: BTC-USD)",
    )
    md_parser.add_argument(
        "--l3",
        action="store_true",
        help="Enable L3 order book tracking",
    )
    md_parser.set_defaults(func=market_data_demo)
    
    oe_parser = subparsers.add_parser(
        "place-order",
        help="Place a test order",
    )
    oe_parser.add_argument(
        "--credentials",
        default="keys/coinbase_credentials.json",
        help="Path to credentials file",
    )
    oe_parser.add_argument("--symbol", required=True, help="Product ID (e.g., BTC-USD)")
    oe_parser.add_argument("--side", required=True, choices=["buy", "sell"])
    oe_parser.add_argument("--quantity", required=True, help="Order quantity")
    oe_parser.add_argument("--price", required=True, help="Limit price")
    oe_parser.set_defaults(func=order_entry_demo)
    
    args = parser.parse_args()
    
    if args.command is None:
        parser.print_help()
        return 1
    
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
