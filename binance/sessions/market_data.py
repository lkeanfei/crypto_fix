"""
Binance FIX Market Data Session Handler.

Handles market data subscriptions and order book updates from the
Binance FIX Market Data API.
"""

import logging
from datetime import datetime
from typing import Callable, Dict, List, Optional

import quickfix as fix
import quickfix44 as fix44

from binance.models import OrderBook
from binance.sessions.base import BinanceFixApplication, SessionType, MessageHandling
from binance.utils import create_market_data_request


logger = logging.getLogger(__name__)


class MarketDataApplication(BinanceFixApplication):
    """
    FIX Application for Binance Market Data sessions.
    
    Supports two subscription types:
    - Book Ticker Stream (depth=1): Updates at every top-of-book change
    - Differential Depth Stream (depth>1): Full depth with 100ms updates
    
    Attributes:
        order_books: Dictionary of symbol -> OrderBook
        subscriptions: Active subscription request IDs
    """
    
    def __init__(
        self,
        api_key: str,
        private_key_path: str,
        sender_comp_id: str,
        on_book_update: Optional[Callable[[str, OrderBook], None]] = None,
        on_logon: Optional[Callable[["fix.SessionID"], None]] = None,
        on_logout: Optional[Callable[["fix.SessionID"], None]] = None,
        auto_subscribe: Optional[List[str]] = None,
        default_depth: int = 1,
    ):
        """
        Initialize Market Data Application.
        
        Args:
            api_key: Binance API key
            private_key_path: Path to Ed25519 private key
            sender_comp_id: Unique session identifier
            on_book_update: Callback when order book is updated
            on_logon: Callback when logon succeeds
            on_logout: Callback when logout occurs
            auto_subscribe: Symbols to auto-subscribe on logon
            default_depth: Default market depth for subscriptions
        """
        super().__init__(
            api_key=api_key,
            private_key_path=private_key_path,
            sender_comp_id=sender_comp_id,
            session_type=SessionType.MARKET_DATA,
            message_handling=MessageHandling.SEQUENTIAL,
            on_logon=on_logon,
            on_logout=on_logout,
        )
        
        self.order_books: Dict[str, OrderBook] = {}
        self.subscriptions: Dict[str, str] = {}
        self._on_book_update = on_book_update
        self._auto_subscribe = auto_subscribe or []
        self._default_depth = default_depth
        self._first_message_received: Dict[str, bool] = {}
    
    def _on_logon_success(self, sessionID: "fix.SessionID") -> None:
        """Auto-subscribe to configured symbols after logon."""
        for symbol in self._auto_subscribe:
            self.subscribe(symbol, depth=self._default_depth)
    
    def subscribe(
        self,
        symbol: str,
        depth: int = 1,
        req_id: Optional[str] = None,
    ) -> str:
        """
        Subscribe to market data for a symbol.
        
        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            depth: Market depth (1 for ticker, >1 for full depth)
            req_id: Optional request ID
            
        Returns:
            Request ID for this subscription
        """
        if symbol not in self.order_books:
            self.order_books[symbol] = OrderBook(symbol)
        
        request = create_market_data_request(symbol, depth, req_id)
        
        md_req_id = fix.MDReqID()
        request.getField(md_req_id)
        actual_req_id = md_req_id.getValue()
        
        self.subscriptions[actual_req_id] = symbol
        self._first_message_received[symbol] = False
        
        if self.send_message(request):
            logger.info(f"Subscribed to {symbol} market data (depth={depth})")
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
        
        request = fix44.MarketDataRequest()
        request.setField(fix.MDReqID(req_id))
        request.setField(fix.SubscriptionRequestType(
            fix.SubscriptionRequestType_DISABLE_PREVIOUS_SNAPSHOT_PLUS_UPDATE_REQUEST
        ))
        request.setField(fix.MarketDepth(0))
        request.setField(fix.NoMDEntryTypes(1))
        
        group = fix44.MarketDataRequest().NoMDEntryTypes()
        group.setField(fix.MDEntryType(fix.MDEntryType_BID))
        request.addGroup(group)
        
        request.setField(fix.NoRelatedSym(1))
        symbol_group = fix44.MarketDataRequest().NoRelatedSym()
        symbol_group.setField(fix.Symbol(symbol))
        request.addGroup(symbol_group)
        
        if self.send_message(request):
            del self.subscriptions[req_id]
            logger.info(f"Unsubscribed from {symbol}")
            return True
        
        return False
    
    def get_order_book(self, symbol: str) -> Optional[OrderBook]:
        """Get the order book for a symbol."""
        return self.order_books.get(symbol)
    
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
        else:
            logger.debug(f"Unhandled message type: {msg_type_value}")
    
    def _handle_snapshot(self, message: "fix.Message") -> None:
        """Handle MarketDataSnapshotFullRefresh<W> message."""
        symbol = self._get_symbol_from_message(message)
        if not symbol or symbol not in self.order_books:
            return
        
        book = self.order_books[symbol]
        bids = []
        asks = []
        
        no_md_entries = fix.NoMDEntries()
        message.getField(no_md_entries)
        num_entries = no_md_entries.getValue()
        
        for i in range(1, num_entries + 1):
            group = fix44.MarketDataSnapshotFullRefresh.NoMDEntries()
            message.getGroup(i, group)
            
            entry_type = fix.MDEntryType()
            group.getField(entry_type)
            
            price = fix.MDEntryPx()
            group.getField(price)
            
            size = fix.MDEntrySize()
            group.getField(size)
            
            if entry_type.getValue() == fix.MDEntryType_BID:
                bids.append((price.getValue(), size.getValue()))
            elif entry_type.getValue() == fix.MDEntryType_OFFER:
                asks.append((price.getValue(), size.getValue()))
        
        book.apply_snapshot(bids, asks)
        self._first_message_received[symbol] = True
        
        logger.debug(f"Snapshot for {symbol}: {len(bids)} bids, {len(asks)} asks")
        
        if self._on_book_update:
            self._on_book_update(symbol, book)
    
    def _handle_incremental(self, message: "fix.Message") -> None:
        """Handle MarketDataIncrementalRefresh<X> message."""
        symbol = self._get_symbol_from_incremental(message)
        if not symbol or symbol not in self.order_books:
            return
        
        book = self.order_books[symbol]
        is_first = not self._first_message_received.get(symbol, False)
        
        no_md_entries = fix.NoMDEntries()
        message.getField(no_md_entries)
        num_entries = no_md_entries.getValue()
        
        for i in range(1, num_entries + 1):
            group = fix44.MarketDataIncrementalRefresh.NoMDEntries()
            message.getGroup(i, group)
            
            entry_type = fix.MDEntryType()
            group.getField(entry_type)
            
            price = fix.MDEntryPx()
            group.getField(price)
            
            size_field = fix.MDEntrySize()
            try:
                group.getField(size_field)
                size = size_field.getValue()
            except fix.FieldNotFound:
                size = 0.0
            
            if is_first:
                action = "0"
            else:
                try:
                    action_field = fix.MDUpdateAction()
                    group.getField(action_field)
                    action = action_field.getValue()
                except fix.FieldNotFound:
                    action = "0"
            
            side = entry_type.getValue()
            
            book.apply_update(
                action=action,
                side=side,
                price=price.getValue(),
                size=size,
            )
        
        self._first_message_received[symbol] = True
        
        if self._on_book_update:
            self._on_book_update(symbol, book)
    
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
    
    def _get_symbol_from_message(self, message: "fix.Message") -> Optional[str]:
        """Extract symbol from a snapshot message."""
        try:
            symbol_field = fix.Symbol()
            message.getField(symbol_field)
            return symbol_field.getValue()
        except fix.FieldNotFound:
            return None
    
    def _get_symbol_from_incremental(self, message: "fix.Message") -> Optional[str]:
        """Extract symbol from an incremental message."""
        try:
            no_md_entries = fix.NoMDEntries()
            message.getField(no_md_entries)
            
            if no_md_entries.getValue() > 0:
                group = fix44.MarketDataIncrementalRefresh.NoMDEntries()
                message.getGroup(1, group)
                
                symbol_field = fix.Symbol()
                group.getField(symbol_field)
                return symbol_field.getValue()
        except fix.FieldNotFound:
            pass
        
        return None
