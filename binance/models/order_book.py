"""
Order book data model with incremental update support.

Maintains a local order book state from FIX MarketDataIncrementalRefresh messages.
Uses SortedDict for efficient price-level operations.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Iterator, Optional

from sortedcontainers import SortedDict


class MDUpdateAction(Enum):
    """FIX MDUpdateAction (279) values."""
    NEW = "0"
    CHANGE = "1"
    DELETE = "2"


class MDEntryType(Enum):
    """FIX MDEntryType (269) values."""
    BID = "0"
    OFFER = "1"
    TRADE = "2"


@dataclass
class OrderBookLevel:
    """A single price level in the order book."""
    price: float
    size: float
    
    def __iter__(self):
        """Allow tuple unpacking: price, size = level."""
        yield self.price
        yield self.size


class OrderBook:
    """
    Order book with support for FIX incremental updates.
    
    Maintains sorted bid (descending) and ask (ascending) price levels.
    Supports both snapshot and incremental update modes.
    
    Attributes:
        symbol: Trading pair
        bids: Bid levels (price -> size), sorted descending by price
        asks: Ask levels (price -> size), sorted ascending by price
        last_update_time: Timestamp of last update
        sequence: Update sequence number
    """
    
    def __init__(self, symbol: str):
        """
        Initialize empty order book.
        
        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
        """
        self.symbol = symbol
        self.bids: SortedDict = SortedDict(lambda x: -x)
        self.asks: SortedDict = SortedDict()
        self.last_update_time: Optional[datetime] = None
        self.sequence: int = 0
        self._is_initialized = False
    
    @property
    def is_initialized(self) -> bool:
        """Check if order book has received initial snapshot."""
        return self._is_initialized
    
    def apply_update(
        self,
        action: str,
        side: str,
        price: float,
        size: float,
    ) -> None:
        """
        Apply a single incremental update to the order book.
        
        Args:
            action: MDUpdateAction - '0'=NEW, '1'=CHANGE, '2'=DELETE
            side: MDEntryType - '0'=BID, '1'=OFFER
            price: Price level
            size: New size at this level
        """
        book = self.bids if side == MDEntryType.BID.value else self.asks
        
        if action == MDUpdateAction.NEW.value:
            book[price] = size
        elif action == MDUpdateAction.CHANGE.value:
            book[price] = size
        elif action == MDUpdateAction.DELETE.value:
            book.pop(price, None)
        
        self.sequence += 1
        self.last_update_time = datetime.utcnow()
        
        if not self._is_initialized:
            self._is_initialized = True
    
    def apply_snapshot(
        self,
        bids: list[tuple[float, float]],
        asks: list[tuple[float, float]],
    ) -> None:
        """
        Apply a full snapshot, replacing current state.
        
        Args:
            bids: List of (price, size) tuples for bid side
            asks: List of (price, size) tuples for ask side
        """
        self.bids.clear()
        self.asks.clear()
        
        for price, size in bids:
            if size > 0:
                self.bids[price] = size
        
        for price, size in asks:
            if size > 0:
                self.asks[price] = size
        
        self.sequence += 1
        self.last_update_time = datetime.utcnow()
        self._is_initialized = True
    
    def best_bid(self) -> Optional[OrderBookLevel]:
        """Get best (highest) bid level."""
        if not self.bids:
            return None
        price = next(iter(self.bids))
        return OrderBookLevel(price=price, size=self.bids[price])
    
    def best_ask(self) -> Optional[OrderBookLevel]:
        """Get best (lowest) ask level."""
        if not self.asks:
            return None
        price = next(iter(self.asks))
        return OrderBookLevel(price=price, size=self.asks[price])
    
    def mid_price(self) -> Optional[float]:
        """Calculate mid price."""
        bid = self.best_bid()
        ask = self.best_ask()
        if bid and ask:
            return (bid.price + ask.price) / 2
        return None
    
    def spread(self) -> Optional[float]:
        """Calculate bid-ask spread."""
        bid = self.best_bid()
        ask = self.best_ask()
        if bid and ask:
            return ask.price - bid.price
        return None
    
    def spread_bps(self) -> Optional[float]:
        """Calculate spread in basis points."""
        mid = self.mid_price()
        spread = self.spread()
        if mid and spread and mid > 0:
            return (spread / mid) * 10000
        return None
    
    def top_bids(self, n: int = 5) -> list[OrderBookLevel]:
        """Get top N bid levels."""
        levels = []
        for i, price in enumerate(self.bids):
            if i >= n:
                break
            levels.append(OrderBookLevel(price=price, size=self.bids[price]))
        return levels
    
    def top_asks(self, n: int = 5) -> list[OrderBookLevel]:
        """Get top N ask levels."""
        levels = []
        for i, price in enumerate(self.asks):
            if i >= n:
                break
            levels.append(OrderBookLevel(price=price, size=self.asks[price]))
        return levels
    
    def total_bid_volume(self, depth: int = 10) -> float:
        """Calculate total bid volume up to depth levels."""
        total = 0.0
        for i, price in enumerate(self.bids):
            if i >= depth:
                break
            total += self.bids[price]
        return total
    
    def total_ask_volume(self, depth: int = 10) -> float:
        """Calculate total ask volume up to depth levels."""
        total = 0.0
        for i, price in enumerate(self.asks):
            if i >= depth:
                break
            total += self.asks[price]
        return total
    
    def imbalance(self, depth: int = 10) -> Optional[float]:
        """
        Calculate order book imbalance.
        
        Returns value between -1 (all asks) and 1 (all bids).
        """
        bid_vol = self.total_bid_volume(depth)
        ask_vol = self.total_ask_volume(depth)
        total = bid_vol + ask_vol
        if total == 0:
            return None
        return (bid_vol - ask_vol) / total
    
    def vwap_bid(self, quantity: float) -> Optional[float]:
        """
        Calculate VWAP for selling a given quantity.
        
        Args:
            quantity: Amount to sell
            
        Returns:
            Volume-weighted average price, or None if insufficient liquidity
        """
        remaining = quantity
        total_value = 0.0
        
        for price in self.bids:
            size = self.bids[price]
            fill_size = min(remaining, size)
            total_value += fill_size * price
            remaining -= fill_size
            if remaining <= 0:
                break
        
        if remaining > 0:
            return None
        
        return total_value / quantity
    
    def vwap_ask(self, quantity: float) -> Optional[float]:
        """
        Calculate VWAP for buying a given quantity.
        
        Args:
            quantity: Amount to buy
            
        Returns:
            Volume-weighted average price, or None if insufficient liquidity
        """
        remaining = quantity
        total_value = 0.0
        
        for price in self.asks:
            size = self.asks[price]
            fill_size = min(remaining, size)
            total_value += fill_size * price
            remaining -= fill_size
            if remaining <= 0:
                break
        
        if remaining > 0:
            return None
        
        return total_value / quantity
    
    def __repr__(self) -> str:
        bid = self.best_bid()
        ask = self.best_ask()
        bid_str = f"{bid.price:.8f}" if bid else "None"
        ask_str = f"{ask.price:.8f}" if ask else "None"
        return f"OrderBook({self.symbol}, bid={bid_str}, ask={ask_str})"
