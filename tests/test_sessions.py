"""Tests for FIX session handlers."""

import pytest
from unittest.mock import Mock, MagicMock, patch
import tempfile
from pathlib import Path

from binance.auth import generate_key_pair
from binance.sessions.base import SessionType, MessageHandling


class TestSessionType:
    """Tests for SessionType enum."""
    
    def test_session_types(self):
        assert SessionType.ORDER_ENTRY.value == "oe"
        assert SessionType.MARKET_DATA.value == "md"
        assert SessionType.DROP_COPY.value == "dc"


class TestMessageHandling:
    """Tests for MessageHandling enum."""
    
    def test_message_handling_values(self):
        assert MessageHandling.UNORDERED.value == 1
        assert MessageHandling.SEQUENTIAL.value == 2


class TestMessageBuilder:
    """Tests for message builder utilities."""
    
    def test_generate_cl_ord_id(self):
        from binance.utils.message_builder import generate_cl_ord_id
        
        id1 = generate_cl_ord_id()
        id2 = generate_cl_ord_id()
        
        assert len(id1) == 32
        assert len(id2) == 32
        assert id1 != id2
        assert id1.isalnum()
    
    def test_side_enum(self):
        from binance.utils.message_builder import Side
        
        assert Side.BUY.value == "1"
        assert Side.SELL.value == "2"
    
    def test_order_type_enum(self):
        from binance.utils.message_builder import OrderType
        
        assert OrderType.MARKET.value == "1"
        assert OrderType.LIMIT.value == "2"
        assert OrderType.STOP.value == "3"
        assert OrderType.STOP_LIMIT.value == "4"
    
    def test_time_in_force_enum(self):
        from binance.utils.message_builder import TimeInForce
        
        assert TimeInForce.GOOD_TILL_CANCEL.value == "1"
        assert TimeInForce.IMMEDIATE_OR_CANCEL.value == "3"
        assert TimeInForce.FILL_OR_KILL.value == "4"


class TestOrderModel:
    """Tests for Order model."""
    
    def test_order_creation(self):
        from binance.models.order import Order, OrderStatus, OrderSide, OrderType
        
        order = Order(
            cl_ord_id="test123",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=1.0,
            price=50000.0,
        )
        
        assert order.cl_ord_id == "test123"
        assert order.symbol == "BTCUSDT"
        assert order.side == OrderSide.BUY
        assert order.quantity == 1.0
        assert order.price == 50000.0
        assert order.status == OrderStatus.PENDING_NEW
    
    def test_order_is_active(self):
        from binance.models.order import Order, OrderStatus, OrderSide, OrderType
        
        order = Order(
            cl_ord_id="test",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=1.0,
        )
        
        order.status = OrderStatus.NEW
        assert order.is_active is True
        
        order.status = OrderStatus.FILLED
        assert order.is_active is False
    
    def test_order_is_complete(self):
        from binance.models.order import Order, OrderStatus, OrderSide, OrderType
        
        order = Order(
            cl_ord_id="test",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=1.0,
        )
        
        order.status = OrderStatus.NEW
        assert order.is_complete is False
        
        order.status = OrderStatus.FILLED
        assert order.is_complete is True
        
        order.status = OrderStatus.CANCELED
        assert order.is_complete is True
    
    def test_order_fill_pct(self):
        from binance.models.order import Order, OrderSide, OrderType
        
        order = Order(
            cl_ord_id="test",
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=10.0,
            cum_qty=5.0,
        )
        
        assert order.fill_pct == 50.0


class TestExecutionReport:
    """Tests for ExecutionReport model."""
    
    def test_execution_report_properties(self):
        from binance.models.execution import ExecutionReport
        from binance.models.order import ExecutionType, OrderStatus, OrderSide, OrderType
        
        report = ExecutionReport(
            cl_ord_id="test",
            order_id="12345",
            exec_id="exec1",
            exec_type=ExecutionType.NEW,
            ord_status=OrderStatus.NEW,
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            price=50000.0,
            order_qty=1.0,
            cum_qty=0.0,
            leaves_qty=1.0,
            avg_px=0.0,
        )
        
        assert report.is_new is True
        assert report.is_fill is False
        assert report.is_canceled is False
        
        report.exec_type = ExecutionType.TRADE
        assert report.is_fill is True
        
        report.exec_type = ExecutionType.CANCELED
        assert report.is_canceled is True


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
