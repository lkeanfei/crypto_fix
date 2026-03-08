"""
FIX 5.0 message construction utilities for Coinbase Exchange API.

Provides helper functions to build properly formatted FIX 5.0 messages
for orders, cancellations, modifications, and market data requests.
"""

from enum import Enum
from typing import Optional
import uuid

import quickfix as fix
import quickfix50 as fix50


class Side(Enum):
    """Order side."""
    BUY = "1"
    SELL = "2"


class OrderType(Enum):
    """Order types supported by Coinbase FIX API."""
    MARKET = "1"
    LIMIT = "2"
    STOP = "3"
    STOP_LIMIT = "4"


class TimeInForce(Enum):
    """Time in force options for Coinbase."""
    DAY = "0"
    GOOD_TILL_CANCEL = "1"
    IMMEDIATE_OR_CANCEL = "3"
    FILL_OR_KILL = "4"
    GOOD_TILL_DATE = "6"
    POST_ONLY = "P"


class SelfTradePrevention(Enum):
    """Coinbase self-trade prevention modes."""
    DECREMENT_AND_CANCEL = "D"
    CANCEL_RESTING = "O"
    CANCEL_INCOMING = "N"
    CANCEL_BOTH = "B"


def generate_cl_ord_id() -> str:
    """Generate a unique client order ID."""
    return str(uuid.uuid4())


def create_new_order_single(
    symbol: str,
    side: Side,
    order_type: OrderType,
    quantity: float,
    price: Optional[float] = None,
    time_in_force: TimeInForce = TimeInForce.GOOD_TILL_CANCEL,
    cl_ord_id: Optional[str] = None,
    stop_price: Optional[float] = None,
    self_trade_prevention: Optional[SelfTradePrevention] = None,
) -> fix50.NewOrderSingle:
    """
    Create a NewOrderSingle<D> message for Coinbase.
    
    Args:
        symbol: Product ID (e.g., 'BTC-USD')
        side: BUY or SELL
        order_type: MARKET, LIMIT, STOP, or STOP_LIMIT
        quantity: Order quantity
        price: Limit price (required for LIMIT and STOP_LIMIT)
        time_in_force: Order duration
        cl_ord_id: Client order ID (auto-generated if not provided)
        stop_price: Stop trigger price (for STOP orders)
        self_trade_prevention: Self-trade prevention mode
        
    Returns:
        Configured NewOrderSingle message
    """
    message = fix50.NewOrderSingle()
    
    message.setField(fix.ClOrdID(cl_ord_id or generate_cl_ord_id()))
    message.setField(fix.Symbol(symbol))
    message.setField(fix.Side(side.value))
    message.setField(fix.OrdType(order_type.value))
    message.setField(fix.OrderQty(quantity))
    message.setField(fix.TimeInForce(time_in_force.value))
    
    message.setField(fix.TransactTime())
    
    if price is not None:
        message.setField(fix.Price(price))
    
    if stop_price is not None:
        message.setField(fix.StopPx(stop_price))
    
    if self_trade_prevention is not None:
        message.setField(fix.CharField(7928, self_trade_prevention.value))
    
    return message


def create_order_cancel_request(
    symbol: str,
    orig_cl_ord_id: str,
    cl_ord_id: Optional[str] = None,
    side: Optional[Side] = None,
    order_qty: Optional[float] = None,
) -> fix50.OrderCancelRequest:
    """
    Create an OrderCancelRequest<F> message.
    
    Args:
        symbol: Product ID
        orig_cl_ord_id: Original client order ID to cancel
        cl_ord_id: New client order ID for this cancel request
        side: Order side
        order_qty: Original order quantity
        
    Returns:
        Configured OrderCancelRequest message
    """
    message = fix50.OrderCancelRequest()
    
    message.setField(fix.ClOrdID(cl_ord_id or generate_cl_ord_id()))
    message.setField(fix.OrigClOrdID(orig_cl_ord_id))
    message.setField(fix.Symbol(symbol))
    message.setField(fix.TransactTime())
    
    if side is not None:
        message.setField(fix.Side(side.value))
    
    if order_qty is not None:
        message.setField(fix.OrderQty(order_qty))
    
    return message


def create_order_cancel_replace(
    symbol: str,
    orig_cl_ord_id: str,
    side: Side,
    order_type: OrderType,
    quantity: float,
    price: Optional[float] = None,
    cl_ord_id: Optional[str] = None,
    time_in_force: TimeInForce = TimeInForce.GOOD_TILL_CANCEL,
) -> fix50.OrderCancelReplaceRequest:
    """
    Create an OrderCancelReplaceRequest<G> message for order modification.
    
    Args:
        symbol: Product ID
        orig_cl_ord_id: Original client order ID to modify
        side: Order side
        order_type: Order type
        quantity: New order quantity
        price: New limit price
        cl_ord_id: New client order ID
        time_in_force: Order duration
        
    Returns:
        Configured OrderCancelReplaceRequest message
    """
    message = fix50.OrderCancelReplaceRequest()
    
    message.setField(fix.ClOrdID(cl_ord_id or generate_cl_ord_id()))
    message.setField(fix.OrigClOrdID(orig_cl_ord_id))
    message.setField(fix.Symbol(symbol))
    message.setField(fix.Side(side.value))
    message.setField(fix.OrdType(order_type.value))
    message.setField(fix.OrderQty(quantity))
    message.setField(fix.TimeInForce(time_in_force.value))
    message.setField(fix.TransactTime())
    
    if price is not None:
        message.setField(fix.Price(price))
    
    return message


def create_market_data_request(
    symbol: str,
    subscription_type: int = 1,
    depth: int = 0,
    req_id: Optional[str] = None,
    include_trades: bool = False,
) -> fix50.MarketDataRequest:
    """
    Create a MarketDataRequest<V> message for Coinbase.
    
    Coinbase supports L3 order book data (full order-by-order feed).
    
    Args:
        symbol: Product ID (e.g., 'BTC-USD')
        subscription_type: 0=Snapshot, 1=Snapshot+Updates, 2=Unsubscribe
        depth: Market depth (0 for full book)
        req_id: Request ID (auto-generated if not provided)
        include_trades: Include trade entries
        
    Returns:
        Configured MarketDataRequest message
    """
    message = fix50.MarketDataRequest()
    
    message.setField(fix.MDReqID(req_id or f"MD_{generate_cl_ord_id()[:8]}"))
    message.setField(fix.SubscriptionRequestType(subscription_type))
    message.setField(fix.MarketDepth(depth))
    
    num_entry_types = 2 if not include_trades else 3
    message.setField(fix.NoMDEntryTypes(num_entry_types))
    
    bid_group = fix50.MarketDataRequest().NoMDEntryTypes()
    bid_group.setField(fix.MDEntryType(fix.MDEntryType_BID))
    message.addGroup(bid_group)
    
    ask_group = fix50.MarketDataRequest().NoMDEntryTypes()
    ask_group.setField(fix.MDEntryType(fix.MDEntryType_OFFER))
    message.addGroup(ask_group)
    
    if include_trades:
        trade_group = fix50.MarketDataRequest().NoMDEntryTypes()
        trade_group.setField(fix.MDEntryType(fix.MDEntryType_TRADE))
        message.addGroup(trade_group)
    
    message.setField(fix.NoRelatedSym(1))
    
    symbol_group = fix50.MarketDataRequest().NoRelatedSym()
    symbol_group.setField(fix.Symbol(symbol))
    message.addGroup(symbol_group)
    
    return message


def create_security_list_request(
    req_id: Optional[str] = None,
) -> fix.Message:
    """
    Create a SecurityListRequest<x> message.
    
    Args:
        req_id: Request ID
        
    Returns:
        SecurityListRequest message
    """
    message = fix.Message()
    message.getHeader().setField(fix.MsgType("x"))
    message.setField(fix.StringField(320, req_id or generate_cl_ord_id()[:16]))
    message.setField(fix.IntField(559, 4))
    
    return message
