"""
Coinbase FIX Market Data Session Handler.

Handles market data subscriptions and order book updates from the
Coinbase FIX Market Data API with L3 (order-by-order) support.
"""

import logging
from datetime import datetime
from typing import Callable, Dict, List, Optional

import quickfix as fix
import quickfix50 as fix50

from coinbase.auth import CoinbaseCredentials
from coinbase.models import OrderBook, L3OrderBook, L3Order
from coinbase.sessions.base import CoinbaseFixApplication, SessionType
from coinbase.utils import create_market_data_request


logger = logging.getLogger(__name__)


class MarketDataApplication(CoinbaseFixApplication):
    """
    FIX Application for Coinbase Market Data sessions.
    
    Supports L3 (order-by-order) market data with full order book depth.
    
    Attributes:
        order_books: Dictionary of symbol -> L3OrderBook
        l2_books: Dictionary of symbol -> OrderBook (aggregated view)
        subscriptions: Active subscription request IDs
    """
    
    def __init__(
        self,
        credentials: CoinbaseCredentials,
        on_book_update: Optional[Callable[[str, L3OrderBook], None]] = None,
        on_l2_update: Optional[Callable[[str, OrderBook], None]] = None,
        on_trade: Optional[Callable[[str, float, float, str], None]] = None,
        on_logon: Optional[Callable[["fix.SessionID"], None]] = None,
        on_logout: Optional[Callable[["fix.SessionID"], None]] = None,
        auto_subscribe: Optional[List[str]] = None,
        use_l3: bool = True,
    ):
        """
        Initialize Market Data Application.
        
        Args:
            credentials: Coinbase API credentials
            on_book_update: Callback when L3 order book is updated
            on_l2_update: Callback when L2 (aggregated) book is updated
            on_trade: Callback for trades (symbol, price, size, side)
            on_logon: Callback when logon succeeds
            on_logout: Callback when logout occurs
            auto_subscribe: Symbols to auto-subscribe on logon
            use_l3: Whether to maintain L3 order book (vs L2 only)
        """
        super().__init__(
            credentials=credentials,
            session_type=SessionType.MARKET_DATA,
            on_logon=on_logon,
            on_logout=on_logout,
        )
        
        self.l3_books: Dict[str, L3OrderBook] = {}
        self.l2_books: Dict[str, OrderBook] = {}
        self.subscriptions: Dict[str, str] = {}
        
        self._on_book_update = on_book_update
        self._on_l2_update = on_l2_update
        self._on_trade = on_trade
        self._auto_subscribe = auto_subscribe or []
        self._use_l3 = use_l3
    
    def _on_logon_success(self, sessionID: "fix.SessionID") -> None:
        """Auto-subscribe to configured symbols after logon."""
        for symbol in self._auto_subscribe:
            self.subscribe(symbol)
    
    def subscribe(
        self,
        symbol: str,
        depth: int = 0,
        include_trades: bool = True,
        req_id: Optional[str] = None,
    ) -> str:
        """
        Subscribe to market data for a symbol.
        
        Args:
            symbol: Product ID (e.g., 'BTC-USD')
            depth: Market depth (0 for full book)
            include_trades: Whether to include trade messages
            req_id: Optional request ID
            
        Returns:
            Request ID for this subscription
        """
        if self._use_l3 and symbol not in self.l3_books:
            self.l3_books[symbol] = L3OrderBook(symbol)
        
        if symbol not in self.l2_books:
            self.l2_books[symbol] = OrderBook(symbol)
        
        request = create_market_data_request(
            symbol=symbol,
            subscription_type=1,
            depth=depth,
            req_id=req_id,
            include_trades=include_trades,
        )
        
        md_req_id = fix.MDReqID()
        request.getField(md_req_id)
        actual_req_id = md_req_id.getValue()
        
        self.subscriptions[actual_req_id] = symbol
        
        if self.send_message(request):
            logger.info(f"Subscribed to {symbol} market data")
        else:
            logger.error(f"Failed to subscribe to {symbol}")
        
        return actual_req_id
    
    def unsubscribe(self, req_id: str) -> bool:
        """
        Unsubscribe from a market data stream.
        
        Args:
            req_id: Request ID from original subscription
            
        Returns:
            True if unsubscribe message was sent
        """
        if req_id not in self.subscriptions:
            logger.warning(f"Unknown subscription ID: {req_id}")
            return False
        
        symbol = self.subscriptions[req_id]
        
        request = create_market_data_request(
            symbol=symbol,
            subscription_type=2,
            req_id=req_id,
        )
        
        if self.send_message(request):
            del self.subscriptions[req_id]
            logger.info(f"Unsubscribed from {symbol}")
            return True
        
        return False
    
    def get_l3_book(self, symbol: str) -> Optional[L3OrderBook]:
        """Get the L3 order book for a symbol."""
        return self.l3_books.get(symbol)
    
    def get_l2_book(self, symbol: str) -> Optional[OrderBook]:
        """Get the L2 (aggregated) order book for a symbol."""
        return self.l2_books.get(symbol)
    
    def _handle_application_message(
        self, message: "fix.Message", sessionID: "fix.SessionID"
    ) -> None:
        """Route incoming market data messages."""
        msg_type = fix.MsgType()
        message.getHeader().getField(msg_type)
        msg_type_value = msg_type.getValue()
        
        if msg_type_value == fix.MsgType_MarketDataSnapshotFullRefresh:
            self._handle_snapshot(message)
        elif msg_type_value == fix.MsgType_MarketDataIncrementalRefresh:
            self._handle_incremental(message)
        elif msg_type_value == fix.MsgType_MarketDataRequestReject:
            self._handle_md_reject(message)
        elif msg_type_value == "f":
            self._handle_security_status(message)
        else:
            logger.debug(f"Unhandled message type: {msg_type_value}")
    
    def _handle_snapshot(self, message: "fix.Message") -> None:
        """Handle MarketDataSnapshotFullRefresh<W> message."""
        symbol = self._get_symbol_from_message(message)
        if not symbol:
            return
        
        no_md_entries = fix.NoMDEntries()
        message.getField(no_md_entries)
        num_entries = no_md_entries.getValue()
        
        bids = []
        asks = []
        
        for i in range(1, num_entries + 1):
            group = fix50.MarketDataSnapshotFullRefresh.NoMDEntries()
            message.getGroup(i, group)
            
            entry_type = fix.MDEntryType()
            group.getField(entry_type)
            
            price = fix.MDEntryPx()
            group.getField(price)
            
            size = fix.MDEntrySize()
            group.getField(size)
            
            order_id = None
            try:
                order_id_field = fix.OrderID()
                group.getField(order_id_field)
                order_id = order_id_field.getValue()
            except fix.FieldNotFound:
                pass
            
            entry_type_val = entry_type.getValue()
            price_val = price.getValue()
            size_val = size.getValue()
            
            if entry_type_val == fix.MDEntryType_BID:
                bids.append((price_val, size_val))
                if self._use_l3 and order_id and symbol in self.l3_books:
                    order = L3Order(
                        order_id=order_id,
                        price=price_val,
                        size=size_val,
                        side="0",
                    )
                    self.l3_books[symbol].add_order(order)
            elif entry_type_val == fix.MDEntryType_OFFER:
                asks.append((price_val, size_val))
                if self._use_l3 and order_id and symbol in self.l3_books:
                    order = L3Order(
                        order_id=order_id,
                        price=price_val,
                        size=size_val,
                        side="1",
                    )
                    self.l3_books[symbol].add_order(order)
        
        if symbol in self.l2_books:
            self.l2_books[symbol].apply_snapshot(bids, asks)
        
        logger.debug(f"Snapshot for {symbol}: {len(bids)} bids, {len(asks)} asks")
        
        if self._on_book_update and symbol in self.l3_books:
            self._on_book_update(symbol, self.l3_books[symbol])
        
        if self._on_l2_update and symbol in self.l2_books:
            self._on_l2_update(symbol, self.l2_books[symbol])
    
    def _handle_incremental(self, message: "fix.Message") -> None:
        """Handle MarketDataIncrementalRefresh<X> message."""
        no_md_entries = fix.NoMDEntries()
        message.getField(no_md_entries)
        num_entries = no_md_entries.getValue()
        
        updated_symbols = set()
        
        for i in range(1, num_entries + 1):
            group = fix50.MarketDataIncrementalRefresh.NoMDEntries()
            message.getGroup(i, group)
            
            symbol_field = fix.Symbol()
            try:
                group.getField(symbol_field)
                symbol = symbol_field.getValue()
            except fix.FieldNotFound:
                continue
            
            entry_type = fix.MDEntryType()
            group.getField(entry_type)
            entry_type_val = entry_type.getValue()
            
            if entry_type_val == fix.MDEntryType_TRADE:
                self._process_trade(group, symbol)
                continue
            
            action_field = fix.MDUpdateAction()
            group.getField(action_field)
            action = action_field.getValue()
            
            price = fix.MDEntryPx()
            group.getField(price)
            
            size_val = 0.0
            try:
                size = fix.MDEntrySize()
                group.getField(size)
                size_val = size.getValue()
            except fix.FieldNotFound:
                pass
            
            order_id = None
            try:
                order_id_field = fix.OrderID()
                group.getField(order_id_field)
                order_id = order_id_field.getValue()
            except fix.FieldNotFound:
                pass
            
            side = entry_type_val
            
            if self._use_l3 and order_id and symbol in self.l3_books:
                self.l3_books[symbol].apply_update(
                    action=action,
                    order_id=order_id,
                    side=side,
                    price=price.getValue(),
                    size=size_val,
                )
            
            if symbol in self.l2_books:
                self.l2_books[symbol].apply_update(
                    action=action,
                    side=side,
                    price=price.getValue(),
                    size=size_val,
                )
            
            updated_symbols.add(symbol)
        
        for symbol in updated_symbols:
            if self._on_book_update and symbol in self.l3_books:
                self._on_book_update(symbol, self.l3_books[symbol])
            
            if self._on_l2_update and symbol in self.l2_books:
                self._on_l2_update(symbol, self.l2_books[symbol])
    
    def _process_trade(self, group, symbol: str) -> None:
        """Process a trade entry from market data."""
        try:
            price_field = fix.MDEntryPx()
            group.getField(price_field)
            price = price_field.getValue()
            
            size_field = fix.MDEntrySize()
            group.getField(size_field)
            size = size_field.getValue()
            
            side = "unknown"
            try:
                side_field = fix.Side()
                group.getField(side_field)
                side = "buy" if side_field.getValue() == "1" else "sell"
            except fix.FieldNotFound:
                pass
            
            if self._on_trade:
                self._on_trade(symbol, price, size, side)
                
        except fix.FieldNotFound:
            pass
    
    def _handle_md_reject(self, message: "fix.Message") -> None:
        """Handle MarketDataRequestReject<Y> message."""
        md_req_id = ""
        text = ""
        
        try:
            req_id_field = fix.MDReqID()
            message.getField(req_id_field)
            md_req_id = req_id_field.getValue()
        except fix.FieldNotFound:
            pass
        
        try:
            text_field = fix.Text()
            message.getField(text_field)
            text = text_field.getValue()
        except fix.FieldNotFound:
            pass
        
        logger.error(f"Market data request rejected: {md_req_id} - {text}")
        
        if md_req_id in self.subscriptions:
            del self.subscriptions[md_req_id]
    
    def _handle_security_status(self, message: "fix.Message") -> None:
        """Handle SecurityStatus<f> message."""
        symbol = ""
        status = ""
        
        try:
            symbol_field = fix.Symbol()
            message.getField(symbol_field)
            symbol = symbol_field.getValue()
        except fix.FieldNotFound:
            pass
        
        try:
            status_field = fix.SecurityTradingStatus()
            message.getField(status_field)
            status = str(status_field.getValue())
        except fix.FieldNotFound:
            pass
        
        logger.info(f"Security status: {symbol} = {status}")
    
    def _get_symbol_from_message(self, message: "fix.Message") -> Optional[str]:
        """Extract symbol from a message."""
        try:
            symbol_field = fix.Symbol()
            message.getField(symbol_field)
            return symbol_field.getValue()
        except fix.FieldNotFound:
            return None
