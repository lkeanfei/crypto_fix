"""Execution report data models for Coinbase."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .order import ExecutionType, OrderStatus, OrderSide, OrderType


@dataclass
class Fill:
    """
    Represents a single fill (trade) on an order.
    """
    fill_id: str
    price: float
    quantity: float
    commission: float = 0.0
    commission_asset: str = ""
    liquidity_indicator: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    @property
    def value(self) -> float:
        return self.price * self.quantity


@dataclass
class ExecutionReport:
    """
    Represents a FIX ExecutionReport<8> message from Coinbase.
    
    Includes Coinbase-specific fields like AggressorIndicator.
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
    aggressor_indicator: Optional[bool] = None
    liquidity_indicator: str = ""
    
    @property
    def is_fill(self) -> bool:
        return self.exec_type in (ExecutionType.FILL, ExecutionType.TRADE)
    
    @property
    def is_partial_fill(self) -> bool:
        return self.exec_type == ExecutionType.PARTIAL_FILL
    
    @property
    def is_new(self) -> bool:
        return self.exec_type == ExecutionType.NEW
    
    @property
    def is_canceled(self) -> bool:
        return self.exec_type == ExecutionType.CANCELED
    
    @property
    def is_rejected(self) -> bool:
        return self.exec_type == ExecutionType.REJECTED
    
    @property
    def is_replaced(self) -> bool:
        return self.exec_type == ExecutionType.REPLACED
    
    @property
    def fill_pct(self) -> float:
        if self.order_qty == 0:
            return 0.0
        return (self.cum_qty / self.order_qty) * 100
    
    @classmethod
    def from_fix_message(cls, message) -> "ExecutionReport":
        """Parse ExecutionReport from a FIX message."""
        import quickfix as fix
        
        def get_field(tag_class, default=None):
            try:
                field = tag_class()
                message.getField(field)
                return field.getValue()
            except fix.FieldNotFound:
                return default
        
        def get_bool_field(tag: int, default=None):
            try:
                field = fix.BooleanField(tag)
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
            aggressor_indicator=get_bool_field(1057),
        )
