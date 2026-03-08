"""
Binance FIX Order Entry Session Handler.

Handles order placement, cancellation, and execution reports from the
Binance FIX Order Entry API.
"""

import logging
from typing import Callable, Dict, List, Optional

import quickfix as fix
import quickfix44 as fix44

from binance.models import Order, OrderStatus, ExecutionReport
from binance.models.order import OrderSide, OrderType
from binance.sessions.base import BinanceFixApplication, SessionType, MessageHandling
from binance.utils.message_builder import (
    Side,
    OrderType as MsgOrderType,
    TimeInForce,
    TriggerDirection,
    SelfTradePreventionMode,
    create_new_order_single,
    create_order_cancel_request,
    create_limit_query,
    generate_cl_ord_id,
)


logger = logging.getLogger(__name__)


class OrderEntryApplication(BinanceFixApplication):
    """
    FIX Application for Binance Order Entry sessions.
    
    Supports placing and canceling orders, and receiving execution reports.
    
    Attributes:
        orders: Dictionary of cl_ord_id -> Order
        execution_reports: List of received ExecutionReport objects
    """
    
    def __init__(
        self,
        api_key: str,
        private_key_path: str,
        sender_comp_id: str,
        on_execution: Optional[Callable[[ExecutionReport], None]] = None,
        on_order_accepted: Optional[Callable[[Order], None]] = None,
        on_order_filled: Optional[Callable[[Order, ExecutionReport], None]] = None,
        on_order_canceled: Optional[Callable[[Order, ExecutionReport], None]] = None,
        on_order_rejected: Optional[Callable[[Order, ExecutionReport], None]] = None,
        on_logon: Optional[Callable[["fix.SessionID"], None]] = None,
        on_logout: Optional[Callable[["fix.SessionID"], None]] = None,
    ):
        """
        Initialize Order Entry Application.
        
        Args:
            api_key: Binance API key
            private_key_path: Path to Ed25519 private key
            sender_comp_id: Unique session identifier
            on_execution: Callback for all execution reports
            on_order_accepted: Callback when order is accepted (NEW)
            on_order_filled: Callback when order is filled
            on_order_canceled: Callback when order is canceled
            on_order_rejected: Callback when order is rejected
            on_logon: Callback when logon succeeds
            on_logout: Callback when logout occurs
        """
        super().__init__(
            api_key=api_key,
            private_key_path=private_key_path,
            sender_comp_id=sender_comp_id,
            session_type=SessionType.ORDER_ENTRY,
            message_handling=MessageHandling.SEQUENTIAL,
            on_logon=on_logon,
            on_logout=on_logout,
        )
        
        self.orders: Dict[str, Order] = {}
        self.execution_reports: List[ExecutionReport] = []
        
        self._on_execution = on_execution
        self._on_order_accepted = on_order_accepted
        self._on_order_filled = on_order_filled
        self._on_order_canceled = on_order_canceled
        self._on_order_rejected = on_order_rejected
    
    def _on_logon_success(self, sessionID: "fix.SessionID") -> None:
        """Called after successful logon."""
        logger.info("Order Entry session ready")
    
    def place_market_order(
        self,
        symbol: str,
        side: Side,
        quantity: float,
        cl_ord_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Place a market order.
        
        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            side: BUY or SELL
            quantity: Order quantity
            cl_ord_id: Client order ID (auto-generated if not provided)
            
        Returns:
            Client order ID if sent successfully, None otherwise
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=MsgOrderType.MARKET,
            quantity=quantity,
            cl_ord_id=cl_ord_id,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=OrderType.MARKET,
            quantity=quantity,
        )
        self.orders[cl_ord_id] = order
        
        if self.send_message(message):
            logger.info(f"Placed market {side.name} order: {symbol} qty={quantity}")
            return cl_ord_id
        else:
            logger.error(f"Failed to place market order for {symbol}")
            del self.orders[cl_ord_id]
            return None
    
    def place_limit_order(
        self,
        symbol: str,
        side: Side,
        quantity: float,
        price: float,
        time_in_force: TimeInForce = TimeInForce.GOOD_TILL_CANCEL,
        cl_ord_id: Optional[str] = None,
        iceberg_qty: Optional[float] = None,
    ) -> Optional[str]:
        """
        Place a limit order.
        
        Args:
            symbol: Trading pair
            side: BUY or SELL
            quantity: Order quantity
            price: Limit price
            time_in_force: GTC, IOC, or FOK
            cl_ord_id: Client order ID
            iceberg_qty: Visible quantity for iceberg orders
            
        Returns:
            Client order ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=MsgOrderType.LIMIT,
            quantity=quantity,
            price=price,
            time_in_force=time_in_force,
            cl_ord_id=cl_ord_id,
            iceberg_qty=iceberg_qty,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=OrderType.LIMIT,
            quantity=quantity,
            price=price,
        )
        self.orders[cl_ord_id] = order
        
        if self.send_message(message):
            logger.info(
                f"Placed limit {side.name} order: {symbol} "
                f"qty={quantity} @ {price}"
            )
            return cl_ord_id
        else:
            logger.error(f"Failed to place limit order for {symbol}")
            del self.orders[cl_ord_id]
            return None
    
    def place_stop_loss_order(
        self,
        symbol: str,
        side: Side,
        quantity: float,
        trigger_price: float,
        cl_ord_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Place a stop-loss market order.
        
        Args:
            symbol: Trading pair
            side: BUY or SELL
            quantity: Order quantity
            trigger_price: Activation price
            cl_ord_id: Client order ID
            
        Returns:
            Client order ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=MsgOrderType.STOP,
            quantity=quantity,
            trigger_price=trigger_price,
            trigger_direction=TriggerDirection.DOWN,
            cl_ord_id=cl_ord_id,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=OrderType.STOP,
            quantity=quantity,
        )
        self.orders[cl_ord_id] = order
        
        if self.send_message(message):
            logger.info(
                f"Placed stop-loss {side.name} order: {symbol} "
                f"qty={quantity} trigger={trigger_price}"
            )
            return cl_ord_id
        else:
            del self.orders[cl_ord_id]
            return None
    
    def place_take_profit_order(
        self,
        symbol: str,
        side: Side,
        quantity: float,
        trigger_price: float,
        cl_ord_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Place a take-profit market order.
        
        Args:
            symbol: Trading pair
            side: BUY or SELL
            quantity: Order quantity
            trigger_price: Activation price
            cl_ord_id: Client order ID
            
        Returns:
            Client order ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=MsgOrderType.STOP,
            quantity=quantity,
            trigger_price=trigger_price,
            trigger_direction=TriggerDirection.UP,
            cl_ord_id=cl_ord_id,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=OrderType.STOP,
            quantity=quantity,
        )
        self.orders[cl_ord_id] = order
        
        if self.send_message(message):
            logger.info(
                f"Placed take-profit {side.name} order: {symbol} "
                f"qty={quantity} trigger={trigger_price}"
            )
            return cl_ord_id
        else:
            del self.orders[cl_ord_id]
            return None
    
    def place_stop_limit_order(
        self,
        symbol: str,
        side: Side,
        quantity: float,
        price: float,
        trigger_price: float,
        time_in_force: TimeInForce = TimeInForce.GOOD_TILL_CANCEL,
        cl_ord_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Place a stop-limit order.
        
        Args:
            symbol: Trading pair
            side: BUY or SELL
            quantity: Order quantity
            price: Limit price after trigger
            trigger_price: Activation price
            time_in_force: GTC, IOC, or FOK
            cl_ord_id: Client order ID
            
        Returns:
            Client order ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=MsgOrderType.STOP_LIMIT,
            quantity=quantity,
            price=price,
            trigger_price=trigger_price,
            trigger_direction=TriggerDirection.DOWN,
            time_in_force=time_in_force,
            cl_ord_id=cl_ord_id,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=OrderType.STOP_LIMIT,
            quantity=quantity,
            price=price,
        )
        self.orders[cl_ord_id] = order
        
        if self.send_message(message):
            logger.info(
                f"Placed stop-limit {side.name} order: {symbol} "
                f"qty={quantity} @ {price} trigger={trigger_price}"
            )
            return cl_ord_id
        else:
            del self.orders[cl_ord_id]
            return None
    
    def cancel_order(
        self,
        symbol: str,
        orig_cl_ord_id: str,
        cl_ord_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Cancel an order.
        
        Args:
            symbol: Trading pair
            orig_cl_ord_id: Original client order ID to cancel
            cl_ord_id: New client order ID for cancel request
            
        Returns:
            Cancel request ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_order_cancel_request(
            symbol=symbol,
            orig_cl_ord_id=orig_cl_ord_id,
            cl_ord_id=cl_ord_id,
        )
        
        if self.send_message(message):
            logger.info(f"Sent cancel request for order {orig_cl_ord_id}")
            return cl_ord_id
        else:
            logger.error(f"Failed to send cancel request for {orig_cl_ord_id}")
            return None
    
    def query_limits(self) -> bool:
        """
        Query current rate limits.
        
        Returns:
            True if query was sent successfully
        """
        message = create_limit_query()
        
        if self.send_message(message):
            logger.info("Sent limit query")
            return True
        else:
            logger.error("Failed to send limit query")
            return False
    
    def get_order(self, cl_ord_id: str) -> Optional[Order]:
        """Get an order by client order ID."""
        return self.orders.get(cl_ord_id)
    
    def get_active_orders(self) -> List[Order]:
        """Get all active (non-terminal) orders."""
        return [order for order in self.orders.values() if order.is_active]
    
    def get_orders_by_symbol(self, symbol: str) -> List[Order]:
        """Get all orders for a symbol."""
        return [
            order for order in self.orders.values()
            if order.symbol == symbol
        ]
    
    def _handle_application_message(
        self, message: "fix.Message", sessionID: "fix.SessionID"
    ) -> None:
        """Route incoming application messages."""
        msg_type = fix.MsgType()
        message.getHeader().getField(msg_type)
        msg_type_value = msg_type.getValue()
        
        if msg_type_value == fix.MsgType_ExecutionReport:
            self._handle_execution_report(message)
        elif msg_type_value == fix.MsgType_OrderCancelReject:
            self._handle_cancel_reject(message)
        elif msg_type_value == "XLR":
            self._handle_limit_response(message)
        else:
            logger.debug(f"Unhandled message type: {msg_type_value}")
    
    def _handle_execution_report(self, message: "fix.Message") -> None:
        """Handle ExecutionReport<8> message."""
        exec_report = ExecutionReport.from_fix_message(message)
        self.execution_reports.append(exec_report)
        
        logger.info(
            f"ExecutionReport: {exec_report.symbol} "
            f"{exec_report.exec_type.name} {exec_report.ord_status.name} "
            f"cum_qty={exec_report.cum_qty} avg_px={exec_report.avg_px}"
        )
        
        if self._on_execution:
            self._on_execution(exec_report)
        
        order = self.orders.get(exec_report.cl_ord_id)
        if order:
            order.update_from_execution(
                status=exec_report.ord_status,
                cum_qty=exec_report.cum_qty,
                avg_px=exec_report.avg_px,
                leaves_qty=exec_report.leaves_qty,
                order_id=exec_report.order_id,
                transact_time=exec_report.transact_time,
            )
            
            if exec_report.is_new and self._on_order_accepted:
                self._on_order_accepted(order)
            elif exec_report.is_fill and self._on_order_filled:
                self._on_order_filled(order, exec_report)
            elif exec_report.is_canceled and self._on_order_canceled:
                self._on_order_canceled(order, exec_report)
            elif exec_report.is_rejected and self._on_order_rejected:
                self._on_order_rejected(order, exec_report)
    
    def _handle_cancel_reject(self, message: "fix.Message") -> None:
        """Handle OrderCancelReject<9> message."""
        orig_cl_ord_id = ""
        text = ""
        
        try:
            orig_field = fix.OrigClOrdID()
            message.getField(orig_field)
            orig_cl_ord_id = orig_field.getValue()
        except fix.FieldNotFound:
            pass
        
        try:
            text_field = fix.Text()
            message.getField(text_field)
            text = text_field.getValue()
        except fix.FieldNotFound:
            pass
        
        logger.warning(f"Cancel rejected for {orig_cl_ord_id}: {text}")
    
    def _handle_limit_response(self, message: "fix.Message") -> None:
        """Handle LimitResponse<XLR> message."""
        logger.info("Received limit response")
        logger.debug(f"Limit response: {message}")
