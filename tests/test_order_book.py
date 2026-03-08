"""Tests for order book model."""

import pytest

from binance.models.order_book import OrderBook, MDUpdateAction, MDEntryType


class TestOrderBook:
    """Tests for OrderBook class."""
    
    def test_empty_book(self):
        """Test empty order book state."""
        book = OrderBook("BTCUSDT")
        
        assert book.best_bid() is None
        assert book.best_ask() is None
        assert book.mid_price() is None
        assert book.spread() is None
        assert not book.is_initialized
    
    def test_apply_snapshot(self):
        """Test applying a full snapshot."""
        book = OrderBook("BTCUSDT")
        
        bids = [(100.0, 1.0), (99.0, 2.0), (98.0, 3.0)]
        asks = [(101.0, 1.5), (102.0, 2.5), (103.0, 3.5)]
        
        book.apply_snapshot(bids, asks)
        
        assert book.is_initialized
        assert book.best_bid().price == 100.0
        assert book.best_bid().size == 1.0
        assert book.best_ask().price == 101.0
        assert book.best_ask().size == 1.5
    
    def test_apply_update_new(self):
        """Test applying NEW update action."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update(
            action=MDUpdateAction.NEW.value,
            side=MDEntryType.BID.value,
            price=100.0,
            size=1.0,
        )
        
        assert book.best_bid().price == 100.0
        assert book.best_bid().size == 1.0
    
    def test_apply_update_change(self):
        """Test applying CHANGE update action."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 1.0)
        book.apply_update(
            action=MDUpdateAction.CHANGE.value,
            side=MDEntryType.BID.value,
            price=100.0,
            size=2.0,
        )
        
        assert book.best_bid().size == 2.0
    
    def test_apply_update_delete(self):
        """Test applying DELETE update action."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 1.0)
        book.apply_update("0", "0", 99.0, 2.0)
        
        book.apply_update(
            action=MDUpdateAction.DELETE.value,
            side=MDEntryType.BID.value,
            price=100.0,
            size=0.0,
        )
        
        assert book.best_bid().price == 99.0
    
    def test_mid_price(self):
        """Test mid price calculation."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 1.0)
        book.apply_update("0", "1", 102.0, 1.0)
        
        assert book.mid_price() == 101.0
    
    def test_spread(self):
        """Test spread calculation."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 1.0)
        book.apply_update("0", "1", 102.0, 1.0)
        
        assert book.spread() == 2.0
    
    def test_spread_bps(self):
        """Test spread in basis points."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 1.0)
        book.apply_update("0", "1", 101.0, 1.0)
        
        spread_bps = book.spread_bps()
        expected = (1.0 / 100.5) * 10000
        
        assert abs(spread_bps - expected) < 0.01
    
    def test_top_bids(self):
        """Test getting top N bid levels."""
        book = OrderBook("BTCUSDT")
        
        for i, price in enumerate([100.0, 99.0, 98.0, 97.0, 96.0]):
            book.apply_update("0", "0", price, float(i + 1))
        
        top3 = book.top_bids(3)
        
        assert len(top3) == 3
        assert top3[0].price == 100.0
        assert top3[1].price == 99.0
        assert top3[2].price == 98.0
    
    def test_top_asks(self):
        """Test getting top N ask levels."""
        book = OrderBook("BTCUSDT")
        
        for i, price in enumerate([101.0, 102.0, 103.0, 104.0, 105.0]):
            book.apply_update("0", "1", price, float(i + 1))
        
        top3 = book.top_asks(3)
        
        assert len(top3) == 3
        assert top3[0].price == 101.0
        assert top3[1].price == 102.0
        assert top3[2].price == 103.0
    
    def test_total_volume(self):
        """Test total volume calculations."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 1.0)
        book.apply_update("0", "0", 99.0, 2.0)
        book.apply_update("0", "1", 101.0, 1.5)
        book.apply_update("0", "1", 102.0, 2.5)
        
        assert book.total_bid_volume(10) == 3.0
        assert book.total_ask_volume(10) == 4.0
    
    def test_imbalance(self):
        """Test order book imbalance calculation."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 3.0)
        book.apply_update("0", "1", 101.0, 1.0)
        
        imbalance = book.imbalance()
        expected = (3.0 - 1.0) / (3.0 + 1.0)
        
        assert abs(imbalance - expected) < 0.001
    
    def test_vwap_bid(self):
        """Test VWAP calculation for selling."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 1.0)
        book.apply_update("0", "0", 99.0, 2.0)
        book.apply_update("0", "0", 98.0, 3.0)
        
        vwap = book.vwap_bid(3.0)
        expected = (100.0 * 1.0 + 99.0 * 2.0) / 3.0
        
        assert abs(vwap - expected) < 0.001
    
    def test_vwap_ask(self):
        """Test VWAP calculation for buying."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "1", 101.0, 1.0)
        book.apply_update("0", "1", 102.0, 2.0)
        book.apply_update("0", "1", 103.0, 3.0)
        
        vwap = book.vwap_ask(3.0)
        expected = (101.0 * 1.0 + 102.0 * 2.0) / 3.0
        
        assert abs(vwap - expected) < 0.001
    
    def test_vwap_insufficient_liquidity(self):
        """Test VWAP returns None for insufficient liquidity."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 100.0, 1.0)
        
        assert book.vwap_bid(10.0) is None
    
    def test_order_book_level_unpacking(self):
        """Test OrderBookLevel tuple unpacking."""
        book = OrderBook("BTCUSDT")
        book.apply_update("0", "0", 100.0, 1.5)
        
        level = book.best_bid()
        price, size = level
        
        assert price == 100.0
        assert size == 1.5
    
    def test_bid_sorting(self):
        """Test bids are sorted descending."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "0", 98.0, 1.0)
        book.apply_update("0", "0", 100.0, 1.0)
        book.apply_update("0", "0", 99.0, 1.0)
        
        top = book.top_bids(3)
        prices = [level.price for level in top]
        
        assert prices == [100.0, 99.0, 98.0]
    
    def test_ask_sorting(self):
        """Test asks are sorted ascending."""
        book = OrderBook("BTCUSDT")
        
        book.apply_update("0", "1", 103.0, 1.0)
        book.apply_update("0", "1", 101.0, 1.0)
        book.apply_update("0", "1", 102.0, 1.0)
        
        top = book.top_asks(3)
        prices = [level.price for level in top]
        
        assert prices == [101.0, 102.0, 103.0]


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
