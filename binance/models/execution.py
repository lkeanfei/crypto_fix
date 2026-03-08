"""Execution report data models."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .order import ExecutionType, OrderStatus, OrderSide, OrderType


@dataclass
class Fill:
    """
    Represents a single fill (trade) on an order.
    
    Attributes:
        fill_id: Unique fill identifier
        price: Fill price
        quantity: Fill quantity
        commission: Commission amount
        commission_asset: Commission asset (e.g., 'BNB')
        timestamp: Fill timestamp
    """
    fill_id: str
    price: float
    quantity: float
    commission: float = 0.0
    commission_asset: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    @property
    def value(self) -> float:
        """Calculate fill value (price * quantity)."""
        return self.price * self.quantity


@dataclass
class ExecutionReport:
    """
    Represents a FIX ExecutionReport<8> message.
    
    Contains all relevant fields from an execution report including
    order status, fill information, and execution details.
    
    Attributes:
        cl_ord_id: Client order ID
        order_id: Exchange order ID
        exec_id: Execution ID
        exec_type: Execution type (NEW, FILL, CANCELED, etc.)
        ord_status: Order status
        symbol: Trading pair
        side: Order side
        order_type: Order type
        price: Order price
        order_qty: Original order quantity
        cum_qty: Cumulative filled quantity
        leaves_qty: Remaining quantity
        avg_px: Average fill price
        last_px: Last fill price
        last_qty: Last fill quantity
        transact_time: Transaction time
        text: Optional text/reason
        error_code: Error code if rejected
    """
    cl_ord_id: str
    order_id: str
    exec_id: str
    exec_type: ExecutionType
    ord_status: OrderStatus
    symbol: str
    side: OrderSide
    order_type: OrderType
    price: float
    order_qty: float
    cum_qty: float
    leaves_qty: float
    avg_px: float
    last_px: float = 0.0
    last_qty: float = 0.0
    transact_time: Optional[datetime] = None
    text: str = ""
    error_code: Optional[int] = None
    
    @property
    def is_fill(self) -> bool:
        """Check if this is a fill execution."""
        return self.exec_type in (ExecutionType.FILL, ExecutionType.TRADE)
    
    @property
    def is_partial_fill(self) -> bool:
        """Check if this is a partial fill."""
        return self.exec_type == ExecutionType.PARTIAL_FILL
    
    @property
    def is_new(self) -> bool:
        """Check if this is a new order acknowledgment."""
        return self.exec_type == ExecutionType.NEW
    
    @property
    def is_canceled(self) -> bool:
        """Check if order was canceled."""
        return self.exec_type == ExecutionType.CANCELED
    
    @property
    def is_rejected(self) -> bool:
        """Check if order was rejected."""
        return self.exec_type == ExecutionType.REJECTED
    
    @property
    def fill_pct(self) -> float:
        """Get fill percentage."""
        if self.order_qty == 0:
            return 0.0
        return (self.cum_qty / self.order_qty) * 100
    
    @classmethod
    def from_fix_message(cls, message) -> "ExecutionReport":
        """
        Parse ExecutionReport from a FIX message.
        
        Args:
            message: QuickFIX Message object
            
        Returns:
            ExecutionReport instance
        """
        import quickfix as fix
        
        def get_field(tag_class, default=None):
            try:
                field = tag_class()
                message.getField(field)
                return field.getValue()
            except fix.FieldNotFound:
                return default
        
        def get_int_field(tag: int, default=None):
            try:
                field = fix.IntField(tag)
                message.getField(field)
                return field.getValue()
            except fix.FieldNotFound:
                return default
        
        exec_type_val = get_field(fix.ExecType, "0")
        ord_status_val = get_field(fix.OrdStatus, "0")
        side_val = get_field(fix.Side, "1")
        ord_type_val = get_field(fix.OrdType, "1")
        
        transact_time = None
        transact_time_str = get_field(fix.TransactTime)
        if transact_time_str:
            try:
                transact_time = datetime.strptime(
                    transact_time_str, "%Y%m%d-%H:%M:%S.%f"
                )
            except ValueError:
                try:
                    transact_time = datetime.strptime(
                        transact_time_str, "%Y%m%d-%H:%M:%S"
                    )
                except ValueError:
                    pass
        
        return cls(
            cl_ord_id=get_field(fix.ClOrdID, ""),
            order_id=get_field(fix.OrderID, ""),
            exec_id=get_field(fix.ExecID, ""),
            exec_type=ExecutionType(exec_type_val),
            ord_status=OrderStatus(ord_status_val),
            symbol=get_field(fix.Symbol, ""),
            side=OrderSide(side_val),
            order_type=OrderType(ord_type_val),
            price=get_field(fix.Price, 0.0),
            order_qty=get_field(fix.OrderQty, 0.0),
            cum_qty=get_field(fix.CumQty, 0.0),
            leaves_qty=get_field(fix.LeavesQty, 0.0),
            avg_px=get_field(fix.AvgPx, 0.0),
            last_px=get_field(fix.LastPx, 0.0),
            last_qty=get_field(fix.LastQty, 0.0),
            transact_time=transact_time,
            text=get_field(fix.Text, ""),
            error_code=get_int_field(25016),
        )
