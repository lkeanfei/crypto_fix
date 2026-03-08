"""
FIX message construction utilities for Binance API.

Provides helper functions to build properly formatted FIX messages
for orders, cancellations, and market data requests.
"""

from enum import Enum
from typing import Optional
import uuid

import quickfix as fix
import quickfix44 as fix44


class Side(Enum):
    """Order side."""
    BUY = "1"
    SELL = "2"


class OrderType(Enum):
    """Order types supported by Binance FIX API."""
    MARKET = "1"
    LIMIT = "2"
    STOP = "3"
    STOP_LIMIT = "4"


class TimeInForce(Enum):
    """Time in force options."""
    GOOD_TILL_CANCEL = "1"
    IMMEDIATE_OR_CANCEL = "3"
    FILL_OR_KILL = "4"


class TriggerDirection(Enum):
    """Trigger price direction for stop orders."""
    UP = "U"    # TakeProfit
    DOWN = "D"  # StopLoss


class SelfTradePreventionMode(Enum):
    """Self-trade prevention modes."""
    NONE = "1"
    EXPIRE_TAKER = "2"
    EXPIRE_MAKER = "3"
    EXPIRE_BOTH = "4"
    DECREMENT = "5"
    TRANSFER = "6"


def generate_cl_ord_id() -> str:
    """Generate a unique client order ID."""
    return str(uuid.uuid4()).replace("-", "")[:36]


def create_new_order_single(
    symbol: str,
    side: Side,
    order_type: OrderType,
    quantity: Optional[float] = None,
    price: Optional[float] = None,
    time_in_force: Optional[TimeInForce] = None,
    cl_ord_id: Optional[str] = None,
    trigger_price: Optional[float] = None,
    trigger_direction: Optional[TriggerDirection] = None,
    iceberg_qty: Optional[float] = None,
    quote_order_qty: Optional[float] = None,
    self_trade_prevention: Optional[SelfTradePreventionMode] = None,
) -> fix44.NewOrderSingle:
    """
    Create a NewOrderSingle<D> message for Binance.
    
    Args:
        symbol: Trading pair (e.g., 'BTCUSDT')
        side: BUY or SELL
        order_type: MARKET, LIMIT, STOP, or STOP_LIMIT
        quantity: Order quantity in base asset
        price: Limit price (required for LIMIT and STOP_LIMIT)
        time_in_force: GTC, IOC, or FOK (required for LIMIT orders)
        cl_ord_id: Client order ID (auto-generated if not provided)
        trigger_price: Activation price for STOP orders
        trigger_direction: UP for TakeProfit, DOWN for StopLoss
        iceberg_qty: Visible quantity for iceberg orders
        quote_order_qty: Quantity in quote asset (for reverse market orders)
        self_trade_prevention: Self-trade prevention mode
        
    Returns:
        Configured NewOrderSingle message
    """
    message = fix44.NewOrderSingle()
    
    message.setField(fix.ClOrdID(cl_ord_id or generate_cl_ord_id()))
    message.setField(fix.Symbol(symbol))
    message.setField(fix.Side(side.value))
    message.setField(fix.OrdType(order_type.value))
    
    if quantity is not None:
        message.setField(fix.OrderQty(quantity))
    
    if quote_order_qty is not None:
        message.setField(fix.CashOrderQty(quote_order_qty))
    
    if price is not None:
        message.setField(fix.Price(price))
    
    if time_in_force is not None:
        message.setField(fix.TimeInForce(time_in_force.value))
    
    if iceberg_qty is not None:
        message.setField(fix.MaxFloor(iceberg_qty))
    
    if trigger_price is not None:
        message.setField(fix.IntField(1100, ord('4')))  # TriggerType = PRICE_MOVEMENT
        message.setField(fix.IntField(1101, ord('1')))  # TriggerAction = ACTIVATE
        message.setField(fix.DoubleField(1102, trigger_price))  # TriggerPrice
        message.setField(fix.IntField(1107, ord('2')))  # TriggerPriceType = LAST_TRADE
        
        if trigger_direction is not None:
            message.setField(fix.CharField(1109, trigger_direction.value))
    
    if self_trade_prevention is not None:
        message.setField(fix.CharField(25001, self_trade_prevention.value))
    
    return message


def create_order_cancel_request(
    symbol: str,
    orig_cl_ord_id: str,
    cl_ord_id: Optional[str] = None,
    side: Optional[Side] = None,
) -> fix44.OrderCancelRequest:
    """
    Create an OrderCancelRequest<F> message.
    
    Args:
        symbol: Trading pair
        orig_cl_ord_id: Original client order ID to cancel
        cl_ord_id: New client order ID for this cancel request
        side: Order side (optional)
        
    Returns:
        Configured OrderCancelRequest message
    """
    message = fix44.OrderCancelRequest()
    
    message.setField(fix.ClOrdID(cl_ord_id or generate_cl_ord_id()))
    message.setField(fix.OrigClOrdID(orig_cl_ord_id))
    message.setField(fix.Symbol(symbol))
    
    if side is not None:
        message.setField(fix.Side(side.value))
    
    return message


def create_limit_query() -> fix.Message:
    """
    Create a LimitQuery<XLQ> message to query rate limits.
    
    Returns:
        LimitQuery message
    """
    message = fix.Message()
    message.getHeader().setField(fix.MsgType("XLQ"))
    return message


def create_market_data_request(
    symbol: str,
    depth: int = 1,
    req_id: Optional[str] = None,
) -> fix44.MarketDataRequest:
    """
    Create a MarketDataRequest<V> message for streaming market data.
    
    Args:
        symbol: Trading pair (e.g., 'BTCUSDT')
        depth: Market depth (1 for top-of-book ticker stream, >1 for depth stream)
        req_id: Request ID (auto-generated if not provided)
        
    Returns:
        Configured MarketDataRequest message
        
    Notes:
        - depth=1: Individual Symbol Book Ticker Stream (updates at every top change)
        - depth>1: Differential Depth Stream (100ms updates with full depth)
    """
    message = fix44.MarketDataRequest()
    
    message.setField(fix.MDReqID(req_id or f"MD_{generate_cl_ord_id()[:16]}"))
    message.setField(fix.SubscriptionRequestType(
        fix.SubscriptionRequestType_SNAPSHOT_PLUS_UPDATES
    ))
    message.setField(fix.MarketDepth(depth))
    message.setField(fix.NoMDEntryTypes(2))
    
    bid_group = fix44.MarketDataRequest().NoMDEntryTypes()
    bid_group.setField(fix.MDEntryType(fix.MDEntryType_BID))
    message.addGroup(bid_group)
    
    ask_group = fix44.MarketDataRequest().NoMDEntryTypes()
    ask_group.setField(fix.MDEntryType(fix.MDEntryType_OFFER))
    message.addGroup(ask_group)
    
    message.setField(fix.NoRelatedSym(1))
    
    symbol_group = fix44.MarketDataRequest().NoRelatedSym()
    symbol_group.setField(fix.Symbol(symbol))
    message.addGroup(symbol_group)
    
    return message
