"""
Order book data models for Coinbase Exchange.

Supports both L2 (price-level aggregated) and L3 (order-by-order) book views.
Coinbase's FIX Market Data API provides full L3 order book data.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, Iterator, List, Optional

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
    """A single price level in the L2 order book."""
    price: float
    size: float
    
    def __iter__(self):
        yield self.price
        yield self.size


@dataclass
class L3Order:
    """
    A single order in the L3 order book.
    
    Coinbase L3 feed includes individual order IDs.
    """
    order_id: str
    price: float
    size: float
    side: str
    timestamp: Optional[datetime] = None
    
    def __hash__(self):
        return hash(self.order_id)


class OrderBook:
    """
    L2 Order book aggregated by price level.
    
    Maintains sorted bid (descending) and ask (ascending) price levels.
    """
    
    def __init__(self, symbol: str):
        self.symbol = symbol
        self.bids: SortedDict = SortedDict(lambda x: -x)
        self.asks: SortedDict = SortedDict()
        self.last_update_time: Optional[datetime] = None
        self.sequence: int = 0
        self._is_initialized = False
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    def apply_update(
        self,
        action: str,
        side: str,
        price: float,
        size: float,
    ) -> None:
        """Apply a single incremental update."""
        book = self.bids if side == MDEntryType.BID.value else self.asks
        
        if action == MDUpdateAction.NEW.value or action == MDUpdateAction.CHANGE.value:
            if size > 0:
                book[price] = size
            else:
                book.pop(price, None)
        elif action == MDUpdateAction.DELETE.value:
            book.pop(price, None)
        
        self.sequence += 1
        self.last_update_time = datetime.utcnow()
        self._is_initialized = True
    
    def apply_snapshot(
        self,
        bids: List[tuple],
        asks: List[tuple],
    ) -> None:
        """Apply a full snapshot."""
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
        if not self.bids:
            return None
        price = next(iter(self.bids))
        return OrderBookLevel(price=price, size=self.bids[price])
    
    def best_ask(self) -> Optional[OrderBookLevel]:
        if not self.asks:
            return None
        price = next(iter(self.asks))
        return OrderBookLevel(price=price, size=self.asks[price])
    
    def mid_price(self) -> Optional[float]:
        bid = self.best_bid()
        ask = self.best_ask()
        if bid and ask:
            return (bid.price + ask.price) / 2
        return None
    
    def spread(self) -> Optional[float]:
        bid = self.best_bid()
        ask = self.best_ask()
        if bid and ask:
            return ask.price - bid.price
        return None
    
    def spread_bps(self) -> Optional[float]:
        mid = self.mid_price()
        spread = self.spread()
        if mid and spread and mid > 0:
            return (spread / mid) * 10000
        return None
    
    def top_bids(self, n: int = 5) -> List[OrderBookLevel]:
        levels = []
        for i, price in enumerate(self.bids):
            if i >= n:
                break
            levels.append(OrderBookLevel(price=price, size=self.bids[price]))
        return levels
    
    def top_asks(self, n: int = 5) -> List[OrderBookLevel]:
        levels = []
        for i, price in enumerate(self.asks):
            if i >= n:
                break
            levels.append(OrderBookLevel(price=price, size=self.asks[price]))
        return levels


class L3OrderBook:
    """
    Full L3 order book with individual order tracking.
    
    Coinbase provides full order-by-order market data through the FIX API.
    This allows tracking individual orders and their priority in the queue.
    """
    
    def __init__(self, symbol: str):
        self.symbol = symbol
        self._orders: Dict[str, L3Order] = {}
        self._bid_prices: SortedDict = SortedDict(lambda x: -x)
        self._ask_prices: SortedDict = SortedDict()
        self.last_update_time: Optional[datetime] = None
        self.sequence: int = 0
    
    @property
    def order_count(self) -> int:
        """Total number of orders in the book."""
        return len(self._orders)
    
    def add_order(self, order: L3Order) -> None:
        """Add a new order to the book."""
        self._orders[order.order_id] = order
        
        price_dict = self._bid_prices if order.side == "0" else self._ask_prices
        
        if order.price not in price_dict:
            price_dict[order.price] = []
        
        price_dict[order.price].append(order.order_id)
        
        self.sequence += 1
        self.last_update_time = datetime.utcnow()
    
    def modify_order(self, order_id: str, new_size: float) -> bool:
        """Modify an existing order's size."""
        if order_id not in self._orders:
            return False
        
        order = self._orders[order_id]
        order.size = new_size
        
        self.sequence += 1
        self.last_update_time = datetime.utcnow()
        return True
    
    def remove_order(self, order_id: str) -> Optional[L3Order]:
        """Remove an order from the book."""
        if order_id not in self._orders:
            return None
        
        order = self._orders.pop(order_id)
        price_dict = self._bid_prices if order.side == "0" else self._ask_prices
        
        if order.price in price_dict:
            price_dict[order.price].remove(order_id)
            if not price_dict[order.price]:
                del price_dict[order.price]
        
        self.sequence += 1
        self.last_update_time = datetime.utcnow()
        return order
    
    def get_order(self, order_id: str) -> Optional[L3Order]:
        """Get an order by ID."""
        return self._orders.get(order_id)
    
    def apply_update(
        self,
        action: str,
        order_id: str,
        side: str,
        price: float,
        size: float,
    ) -> None:
        """Apply an L3 update from FIX message."""
        if action == MDUpdateAction.NEW.value:
            order = L3Order(
                order_id=order_id,
                price=price,
                size=size,
                side=side,
            )
            self.add_order(order)
        elif action == MDUpdateAction.CHANGE.value:
            self.modify_order(order_id, size)
        elif action == MDUpdateAction.DELETE.value:
            self.remove_order(order_id)
    
    def to_l2(self) -> OrderBook:
        """Convert L3 book to aggregated L2 view."""
        l2_book = OrderBook(self.symbol)
        
        for price, order_ids in self._bid_prices.items():
            total_size = sum(
                self._orders[oid].size for oid in order_ids
                if oid in self._orders
            )
            if total_size > 0:
                l2_book.bids[price] = total_size
        
        for price, order_ids in self._ask_prices.items():
            total_size = sum(
                self._orders[oid].size for oid in order_ids
                if oid in self._orders
            )
            if total_size > 0:
                l2_book.asks[price] = total_size
        
        l2_book._is_initialized = True
        return l2_book
    
    def best_bid(self) -> Optional[OrderBookLevel]:
        """Get best bid (aggregated)."""
        if not self._bid_prices:
            return None
        
        price = next(iter(self._bid_prices))
        total_size = sum(
            self._orders[oid].size for oid in self._bid_prices[price]
            if oid in self._orders
        )
        return OrderBookLevel(price=price, size=total_size)
    
    def best_ask(self) -> Optional[OrderBookLevel]:
        """Get best ask (aggregated)."""
        if not self._ask_prices:
            return None
        
        price = next(iter(self._ask_prices))
        total_size = sum(
            self._orders[oid].size for oid in self._ask_prices[price]
            if oid in self._orders
        )
        return OrderBookLevel(price=price, size=total_size)
    
    def orders_at_price(self, price: float, side: str) -> List[L3Order]:
        """Get all orders at a specific price level."""
        price_dict = self._bid_prices if side == "0" else self._ask_prices
        
        if price not in price_dict:
            return []
        
        return [
            self._orders[oid] for oid in price_dict[price]
            if oid in self._orders
        ]
    
    def queue_position(self, order_id: str) -> Optional[int]:
        """
        Get the queue position of an order at its price level.
        
        Returns 0 if the order is first in queue.
        """
        if order_id not in self._orders:
            return None
        
        order = self._orders[order_id]
        price_dict = self._bid_prices if order.side == "0" else self._ask_prices
        
        if order.price not in price_dict:
            return None
        
        try:
            return price_dict[order.price].index(order_id)
        except ValueError:
            return None
