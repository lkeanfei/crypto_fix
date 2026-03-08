"""
Coinbase FIX Order Entry Session Handler.

Handles order placement, cancellation, modification, and execution reports
from the Coinbase FIX Order Entry API.
"""

import logging
from typing import Callable, Dict, List, Optional

import quickfix as fix
import quickfix50 as fix50

from coinbase.auth import CoinbaseCredentials
from coinbase.models import Order, OrderStatus, ExecutionReport
from coinbase.models.order import OrderSide, OrderType as ModelOrderType, TimeInForce as ModelTIF
from coinbase.sessions.base import CoinbaseFixApplication, SessionType
from coinbase.utils.message_builder import (
    Side,
    OrderType,
    TimeInForce,
    SelfTradePrevention,
    create_new_order_single,
    create_order_cancel_request,
    create_order_cancel_replace,
    generate_cl_ord_id,
)


logger = logging.getLogger(__name__)


class OrderEntryApplication(CoinbaseFixApplication):
    """
    FIX Application for Coinbase Order Entry sessions.
    
    Supports placing, canceling, and modifying orders with execution reports.
    
    Attributes:
        orders: Dictionary of cl_ord_id -> Order
        execution_reports: List of received ExecutionReport objects
    """
    
    def __init__(
        self,
        credentials: CoinbaseCredentials,
        on_execution: Optional[Callable[[ExecutionReport], None]] = None,
        on_order_accepted: Optional[Callable[[Order], None]] = None,
        on_order_filled: Optional[Callable[[Order, ExecutionReport], None]] = None,
        on_order_canceled: Optional[Callable[[Order, ExecutionReport], None]] = None,
        on_order_rejected: Optional[Callable[[Order, ExecutionReport], None]] = None,
        on_order_replaced: Optional[Callable[[Order, ExecutionReport], None]] = None,
        on_logon: Optional[Callable[["fix.SessionID"], None]] = None,
        on_logout: Optional[Callable[["fix.SessionID"], None]] = None,
    ):
        """
        Initialize Order Entry Application.
        
        Args:
            credentials: Coinbase API credentials
            on_execution: Callback for all execution reports
            on_order_accepted: Callback when order is accepted (NEW)
            on_order_filled: Callback when order is filled
            on_order_canceled: Callback when order is canceled
            on_order_rejected: Callback when order is rejected
            on_order_replaced: Callback when order is replaced/modified
            on_logon: Callback when logon succeeds
            on_logout: Callback when logout occurs
        """
        super().__init__(
            credentials=credentials,
            session_type=SessionType.ORDER_ENTRY,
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
        self._on_order_replaced = on_order_replaced
    
    def _on_logon_success(self, sessionID: "fix.SessionID") -> None:
        """Called after successful logon."""
        logger.info("Coinbase Order Entry session ready")
    
    def place_market_order(
        self,
        symbol: str,
        side: Side,
        quantity: float,
        cl_ord_id: Optional[str] = None,
        self_trade_prevention: Optional[SelfTradePrevention] = None,
    ) -> Optional[str]:
        """
        Place a market order.
        
        Args:
            symbol: Product ID (e.g., 'BTC-USD')
            side: BUY or SELL
            quantity: Order quantity
            cl_ord_id: Client order ID (auto-generated if not provided)
            self_trade_prevention: Self-trade prevention mode
            
        Returns:
            Client order ID if sent successfully, None otherwise
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=OrderType.MARKET,
            quantity=quantity,
            cl_ord_id=cl_ord_id,
            self_trade_prevention=self_trade_prevention,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=ModelOrderType.MARKET,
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
        self_trade_prevention: Optional[SelfTradePrevention] = None,
        post_only: bool = False,
    ) -> Optional[str]:
        """
        Place a limit order.
        
        Args:
            symbol: Product ID
            side: BUY or SELL
            quantity: Order quantity
            price: Limit price
            time_in_force: Order duration
            cl_ord_id: Client order ID
            self_trade_prevention: Self-trade prevention mode
            post_only: If True, use POST_ONLY time in force
            
        Returns:
            Client order ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        actual_tif = TimeInForce.POST_ONLY if post_only else time_in_force
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=OrderType.LIMIT,
            quantity=quantity,
            price=price,
            time_in_force=actual_tif,
            cl_ord_id=cl_ord_id,
            self_trade_prevention=self_trade_prevention,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=ModelOrderType.LIMIT,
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
    
    def place_stop_order(
        self,
        symbol: str,
        side: Side,
        quantity: float,
        stop_price: float,
        cl_ord_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Place a stop (market) order.
        
        Args:
            symbol: Product ID
            side: BUY or SELL
            quantity: Order quantity
            stop_price: Stop trigger price
            cl_ord_id: Client order ID
            
        Returns:
            Client order ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=OrderType.STOP,
            quantity=quantity,
            stop_price=stop_price,
            cl_ord_id=cl_ord_id,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=ModelOrderType.STOP,
            quantity=quantity,
        )
        self.orders[cl_ord_id] = order
        
        if self.send_message(message):
            logger.info(
                f"Placed stop {side.name} order: {symbol} "
                f"qty={quantity} stop={stop_price}"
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
        stop_price: float,
        time_in_force: TimeInForce = TimeInForce.GOOD_TILL_CANCEL,
        cl_ord_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Place a stop-limit order.
        
        Args:
            symbol: Product ID
            side: BUY or SELL
            quantity: Order quantity
            price: Limit price after trigger
            stop_price: Stop trigger price
            time_in_force: Order duration
            cl_ord_id: Client order ID
            
        Returns:
            Client order ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_new_order_single(
            symbol=symbol,
            side=side,
            order_type=OrderType.STOP_LIMIT,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
            time_in_force=time_in_force,
            cl_ord_id=cl_ord_id,
        )
        
        order = Order(
            cl_ord_id=cl_ord_id,
            symbol=symbol,
            side=OrderSide.BUY if side == Side.BUY else OrderSide.SELL,
            order_type=ModelOrderType.STOP_LIMIT,
            quantity=quantity,
            price=price,
        )
        self.orders[cl_ord_id] = order
        
        if self.send_message(message):
            logger.info(
                f"Placed stop-limit {side.name} order: {symbol} "
                f"qty={quantity} @ {price} stop={stop_price}"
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
        side: Optional[Side] = None,
    ) -> Optional[str]:
        """
        Cancel an order.
        
        Args:
            symbol: Product ID
            orig_cl_ord_id: Original client order ID to cancel
            cl_ord_id: New client order ID for cancel request
            side: Order side (optional but recommended)
            
        Returns:
            Cancel request ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        order_qty = None
        if orig_cl_ord_id in self.orders:
            order_qty = self.orders[orig_cl_ord_id].quantity
            if side is None:
                orig_side = self.orders[orig_cl_ord_id].side
                side = Side.BUY if orig_side == OrderSide.BUY else Side.SELL
        
        message = create_order_cancel_request(
            symbol=symbol,
            orig_cl_ord_id=orig_cl_ord_id,
            cl_ord_id=cl_ord_id,
            side=side,
            order_qty=order_qty,
        )
        
        if self.send_message(message):
            logger.info(f"Sent cancel request for order {orig_cl_ord_id}")
            return cl_ord_id
        else:
            logger.error(f"Failed to send cancel request for {orig_cl_ord_id}")
            return None
    
    def modify_order(
        self,
        symbol: str,
        orig_cl_ord_id: str,
        side: Side,
        quantity: float,
        price: float,
        order_type: OrderType = OrderType.LIMIT,
        time_in_force: TimeInForce = TimeInForce.GOOD_TILL_CANCEL,
        cl_ord_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Modify an existing order (cancel/replace).
        
        Args:
            symbol: Product ID
            orig_cl_ord_id: Original client order ID to modify
            side: Order side
            quantity: New order quantity
            price: New limit price
            order_type: Order type
            time_in_force: Order duration
            cl_ord_id: New client order ID
            
        Returns:
            New client order ID if sent successfully
        """
        cl_ord_id = cl_ord_id or generate_cl_ord_id()
        
        message = create_order_cancel_replace(
            symbol=symbol,
            orig_cl_ord_id=orig_cl_ord_id,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            cl_ord_id=cl_ord_id,
            time_in_force=time_in_force,
        )
        
        if self.send_message(message):
            logger.info(
                f"Sent modify request for {orig_cl_ord_id} -> {cl_ord_id}: "
                f"qty={quantity} @ {price}"
            )
            return cl_ord_id
        else:
            logger.error(f"Failed to send modify request for {orig_cl_ord_id}")
            return None
    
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
        elif msg_type_value == fix.MsgType_BusinessMessageReject:
            self._handle_business_reject(message)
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
            elif exec_report.is_replaced and self._on_order_replaced:
                self._on_order_replaced(order, exec_report)
    
    def _handle_cancel_reject(self, message: "fix.Message") -> None:
        """Handle OrderCancelReject<9> message."""
        orig_cl_ord_id = ""
        text = ""
        reject_reason = ""
        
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
        
        try:
            reason_field = fix.CxlRejReason()
            message.getField(reason_field)
            reject_reason = str(reason_field.getValue())
        except fix.FieldNotFound:
            pass
        
        logger.warning(
            f"Cancel rejected for {orig_cl_ord_id}: {text} (reason: {reject_reason})"
        )
    
    def _handle_business_reject(self, message: "fix.Message") -> None:
        """Handle BusinessMessageReject<j> message."""
        text = ""
        ref_msg_type = ""
        
        try:
            text_field = fix.Text()
            message.getField(text_field)
            text = text_field.getValue()
        except fix.FieldNotFound:
            pass
        
        try:
            ref_field = fix.RefMsgType()
            message.getField(ref_field)
            ref_msg_type = ref_field.getValue()
        except fix.FieldNotFound:
            pass
        
        logger.error(f"Business reject for {ref_msg_type}: {text}")
