"""
Binance FIX Client Main Entry Point.

Provides session management and orchestration for Order Entry,
Market Data, and Drop Copy FIX sessions.
"""

import argparse
import logging
import os
import signal
import sys
import time
from pathlib import Path
from typing import Optional

import quickfix as fix

from binance.auth import generate_key_pair, get_public_key_pem, load_private_key
from binance.sessions import (
    OrderEntryApplication,
    MarketDataApplication,
    DropCopyApplication,
)
from binance.models import OrderBook, ExecutionReport
from binance.utils.message_builder import Side, TimeInForce


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class BinanceFixClient:
    """
    High-level client for managing Binance FIX sessions.
    
    Manages Order Entry, Market Data, and Drop Copy sessions with
    a unified interface.
    """
    
    def __init__(
        self,
        api_key: str,
        private_key_path: str,
        config_dir: str = "binance/config",
    ):
        """
        Initialize the Binance FIX Client.
        
        Args:
            api_key: Binance API key with FIX_API permission
            private_key_path: Path to Ed25519 private key file
            config_dir: Directory containing QuickFIX config files
        """
        self.api_key = api_key
        self.private_key_path = private_key_path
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
        sender_comp_id: str = "FIXOE001",
        on_execution: Optional[callable] = None,
    ) -> OrderEntryApplication:
        """
        Start an Order Entry session.
        
        Args:
            sender_comp_id: Unique session identifier
            on_execution: Callback for execution reports
            
        Returns:
            OrderEntryApplication instance
        """
        config_path = self.config_dir / "fix_oe.cfg"
        
        self._oe_app = OrderEntryApplication(
            api_key=self.api_key,
            private_key_path=self.private_key_path,
            sender_comp_id=sender_comp_id,
            on_execution=on_execution,
        )
        
        settings = fix.SessionSettings(str(config_path))
        store_factory = fix.FileStoreFactory(settings)
        log_factory = fix.FileLogFactory(settings)
        
        self._oe_initiator = fix.SocketInitiator(
            self._oe_app, store_factory, settings, log_factory
        )
        self._oe_initiator.start()
        
        logger.info("Order Entry session started")
        return self._oe_app
    
    def start_market_data(
        self,
        sender_comp_id: str = "FIXMD001",
        auto_subscribe: Optional[list] = None,
        on_book_update: Optional[callable] = None,
    ) -> MarketDataApplication:
        """
        Start a Market Data session.
        
        Args:
            sender_comp_id: Unique session identifier
            auto_subscribe: Symbols to auto-subscribe on logon
            on_book_update: Callback when order book updates
            
        Returns:
            MarketDataApplication instance
        """
        config_path = self.config_dir / "fix_md.cfg"
        
        self._md_app = MarketDataApplication(
            api_key=self.api_key,
            private_key_path=self.private_key_path,
            sender_comp_id=sender_comp_id,
            auto_subscribe=auto_subscribe or [],
            on_book_update=on_book_update,
        )
        
        settings = fix.SessionSettings(str(config_path))
        store_factory = fix.FileStoreFactory(settings)
        log_factory = fix.FileLogFactory(settings)
        
        self._md_initiator = fix.SocketInitiator(
            self._md_app, store_factory, settings, log_factory
        )
        self._md_initiator.start()
        
        logger.info("Market Data session started")
        return self._md_app
    
    def start_drop_copy(
        self,
        sender_comp_id: str = "FIXDC001",
        on_execution: Optional[callable] = None,
    ) -> DropCopyApplication:
        """
        Start a Drop Copy session.
        
        Args:
            sender_comp_id: Unique session identifier
            on_execution: Callback for execution reports
            
        Returns:
            DropCopyApplication instance
        """
        config_path = self.config_dir / "fix_dc.cfg"
        
        self._dc_app = DropCopyApplication(
            api_key=self.api_key,
            private_key_path=self.private_key_path,
            sender_comp_id=sender_comp_id,
            on_execution=on_execution,
        )
        
        settings = fix.SessionSettings(str(config_path))
        store_factory = fix.FileStoreFactory(settings)
        log_factory = fix.FileLogFactory(settings)
        
        self._dc_initiator = fix.SocketInitiator(
            self._dc_app, store_factory, settings, log_factory
        )
        self._dc_initiator.start()
        
        logger.info("Drop Copy session started")
        return self._dc_app
    
    def stop_all(self) -> None:
        """Stop all active sessions."""
        if self._oe_initiator:
            self._oe_initiator.stop()
            logger.info("Order Entry session stopped")
        
        if self._md_initiator:
            self._md_initiator.stop()
            logger.info("Market Data session stopped")
        
        if self._dc_initiator:
            self._dc_initiator.stop()
            logger.info("Drop Copy session stopped")
        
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


def generate_keys_command(args):
    """Generate Ed25519 key pair for Binance FIX API."""
    private_path = Path(args.private_key)
    public_path = Path(args.public_key)
    
    if private_path.exists() and not args.force:
        print(f"Private key already exists: {private_path}")
        print("Use --force to overwrite")
        return 1
    
    private_key, public_key = generate_key_pair(private_path, public_path)
    
    print(f"Generated Ed25519 key pair:")
    print(f"  Private key: {private_path}")
    print(f"  Public key:  {public_path}")
    print()
    print("Register this public key with Binance:")
    print("-" * 60)
    print(get_public_key_pem(private_key))
    print("-" * 60)
    print()
    print("Testnet: https://testnet.binance.vision/")
    print("Production: https://www.binance.com/en/my/settings/api-management")
    
    return 0


def market_data_demo(args):
    """Demo: Subscribe to market data and print order book updates."""
    def on_book_update(symbol: str, book: OrderBook):
        bid = book.best_bid()
        ask = book.best_ask()
        if bid and ask:
            spread = book.spread()
            print(
                f"{symbol}: bid={bid.price:.2f} ({bid.size:.4f}) | "
                f"ask={ask.price:.2f} ({ask.size:.4f}) | "
                f"spread={spread:.2f}"
            )
    
    client = BinanceFixClient(
        api_key=args.api_key,
        private_key_path=args.private_key,
    )
    
    md_app = client.start_market_data(
        auto_subscribe=args.symbols.split(","),
        on_book_update=on_book_update,
    )
    
    print(f"Subscribing to: {args.symbols}")
    print("Press Ctrl+C to stop")
    
    client.run()
    return 0


def order_entry_demo(args):
    """Demo: Place a test order."""
    def on_execution(report: ExecutionReport):
        print(
            f"Execution: {report.symbol} {report.exec_type.name} "
            f"{report.ord_status.name} "
            f"qty={report.cum_qty}/{report.order_qty} @ {report.avg_px}"
        )
    
    client = BinanceFixClient(
        api_key=args.api_key,
        private_key_path=args.private_key,
    )
    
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
        description="Binance FIX Client",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    gen_parser = subparsers.add_parser(
        "generate-keys",
        help="Generate Ed25519 key pair for FIX authentication",
    )
    gen_parser.add_argument(
        "--private-key",
        default="keys/private_key.pem",
        help="Path for private key (default: keys/private_key.pem)",
    )
    gen_parser.add_argument(
        "--public-key",
        default="keys/public_key.pem",
        help="Path for public key (default: keys/public_key.pem)",
    )
    gen_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing keys",
    )
    gen_parser.set_defaults(func=generate_keys_command)
    
    md_parser = subparsers.add_parser(
        "market-data",
        help="Subscribe to market data",
    )
    md_parser.add_argument("--api-key", required=True, help="Binance API key")
    md_parser.add_argument("--private-key", required=True, help="Path to private key")
    md_parser.add_argument(
        "--symbols",
        default="BTCUSDT",
        help="Comma-separated symbols (default: BTCUSDT)",
    )
    md_parser.set_defaults(func=market_data_demo)
    
    oe_parser = subparsers.add_parser(
        "place-order",
        help="Place a test order",
    )
    oe_parser.add_argument("--api-key", required=True, help="Binance API key")
    oe_parser.add_argument("--private-key", required=True, help="Path to private key")
    oe_parser.add_argument("--symbol", required=True, help="Trading pair")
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
