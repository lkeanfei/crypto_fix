"""Order data models for Coinbase."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class OrderStatus(Enum):
    """FIX OrdStatus (39) values."""
    NEW = "0"
    PARTIALLY_FILLED = "1"
    FILLED = "2"
    DONE_FOR_DAY = "3"
    CANCELED = "4"
    REPLACED = "5"
    PENDING_CANCEL = "6"
    STOPPED = "7"
    REJECTED = "8"
    SUSPENDED = "9"
    PENDING_NEW = "A"
    CALCULATED = "B"
    EXPIRED = "C"
    PENDING_REPLACE = "E"


class ExecutionType(Enum):
    """FIX ExecType (150) values."""
    NEW = "0"
    PARTIAL_FILL = "1"
    FILL = "2"
    DONE_FOR_DAY = "3"
    CANCELED = "4"
    REPLACED = "5"
    PENDING_CANCEL = "6"
    STOPPED = "7"
    REJECTED = "8"
    SUSPENDED = "9"
    PENDING_NEW = "A"
    CALCULATED = "B"
    EXPIRED = "C"
    RESTATED = "D"
    PENDING_REPLACE = "E"
    TRADE = "F"
    TRADE_CORRECT = "G"
    TRADE_CANCEL = "H"
    ORDER_STATUS = "I"


class OrderSide(Enum):
    """Order side."""
    BUY = "1"
    SELL = "2"


class OrderType(Enum):
    """Order type."""
    MARKET = "1"
    LIMIT = "2"
    STOP = "3"
    STOP_LIMIT = "4"


class TimeInForce(Enum):
    """Time in force values."""
    DAY = "0"
    GOOD_TILL_CANCEL = "1"
    AT_THE_OPENING = "2"
    IMMEDIATE_OR_CANCEL = "3"
    FILL_OR_KILL = "4"
    GOOD_TILL_CROSSING = "5"
    GOOD_TILL_DATE = "6"
    POST_ONLY = "P"


class SelfTradePrevention(Enum):
    """Coinbase self-trade prevention modes."""
    DECREMENT_AND_CANCEL = "D"
    CANCEL_RESTING = "O"
    CANCEL_INCOMING = "N"
    CANCEL_BOTH = "B"


@dataclass
class Order:
    """
    Represents an order on Coinbase Exchange.
    
    Attributes:
        cl_ord_id: Client order ID
        symbol: Product ID (e.g., 'BTC-USD')
        side: BUY or SELL
        order_type: Order type
        quantity: Order quantity
        price: Limit price (if applicable)
        status: Current order status
        cum_qty: Cumulative filled quantity
        avg_px: Average fill price
        leaves_qty: Remaining quantity
        order_id: Exchange order ID
        transact_time: Last transaction time
    """
    cl_ord_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    price: Optional[float] = None
    time_in_force: TimeInForce = TimeInForce.GOOD_TILL_CANCEL
    status: OrderStatus = OrderStatus.PENDING_NEW
    cum_qty: float = 0.0
    avg_px: float = 0.0
    leaves_qty: float = 0.0
    order_id: Optional[str] = None
    transact_time: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    self_trade_prevention: Optional[SelfTradePrevention] = None
    
    @property
    def is_active(self) -> bool:
        """Check if order is still active."""
        return self.status in (
            OrderStatus.NEW,
            OrderStatus.PARTIALLY_FILLED,
            OrderStatus.PENDING_NEW,
            OrderStatus.PENDING_CANCEL,
            OrderStatus.PENDING_REPLACE,
        )
    
    @property
    def is_complete(self) -> bool:
        """Check if order is in a terminal state."""
        return self.status in (
            OrderStatus.FILLED,
            OrderStatus.CANCELED,
            OrderStatus.REJECTED,
            OrderStatus.EXPIRED,
        )
    
    @property
    def fill_pct(self) -> float:
        """Get fill percentage."""
        if self.quantity == 0:
            return 0.0
        return (self.cum_qty / self.quantity) * 100
    
    def update_from_execution(
        self,
        status: OrderStatus,
        cum_qty: float,
        avg_px: float,
        leaves_qty: float,
        order_id: Optional[str] = None,
        transact_time: Optional[datetime] = None,
    ) -> None:
        """Update order state from an execution report."""
        self.status = status
        self.cum_qty = cum_qty
        self.avg_px = avg_px
        self.leaves_qty = leaves_qty
        
        if order_id:
            self.order_id = order_id
        if transact_time:
            self.transact_time = transact_time
