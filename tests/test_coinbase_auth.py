"""Tests for Coinbase authentication module."""

import json
import tempfile
from pathlib import Path

import pytest

from coinbase.auth.credentials import (
    CoinbaseCredentials,
    load_credentials,
    save_credentials,
)
from coinbase.auth.signature import (
    compute_logon_signature,
    create_logon_fields,
    get_utc_timestamp,
    verify_signature_timestamp,
)


class TestCoinbaseCredentials:
    """Tests for CoinbaseCredentials class."""
    
    def test_credentials_creation(self):
        """Test creating credentials."""
        creds = CoinbaseCredentials(
            api_key="test-key",
            api_secret="dGVzdC1zZWNyZXQ=",
            passphrase="test-pass",
        )
        
        assert creds.api_key == "test-key"
        assert creds.api_secret == "dGVzdC1zZWNyZXQ="
        assert creds.passphrase == "test-pass"
    
    def test_credentials_validate(self):
        """Test credentials validation."""
        valid = CoinbaseCredentials("key", "secret", "pass")
        assert valid.validate() is True
        
        invalid = CoinbaseCredentials("", "secret", "pass")
        assert invalid.validate() is False
    
    def test_credentials_to_dict(self):
        """Test converting credentials to dict."""
        creds = CoinbaseCredentials("key", "secret", "pass")
        d = creds.to_dict()
        
        assert d["api_key"] == "key"
        assert d["api_secret"] == "secret"
        assert d["passphrase"] == "pass"
    
    def test_credentials_from_dict(self):
        """Test creating credentials from dict."""
        d = {"api_key": "key", "api_secret": "secret", "passphrase": "pass"}
        creds = CoinbaseCredentials.from_dict(d)
        
        assert creds.api_key == "key"
        assert creds.api_secret == "secret"
        assert creds.passphrase == "pass"


class TestCredentialsIO:
    """Tests for credentials file I/O."""
    
    def test_save_and_load_credentials(self):
        """Test saving and loading credentials."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "creds.json"
            
            original = CoinbaseCredentials("key", "secret", "pass")
            save_credentials(original, path)
            
            loaded = load_credentials(path)
            
            assert loaded.api_key == original.api_key
            assert loaded.api_secret == original.api_secret
            assert loaded.passphrase == original.passphrase
    
    def test_load_missing_file(self):
        """Test loading non-existent file raises error."""
        with pytest.raises(FileNotFoundError):
            load_credentials("/nonexistent/path.json")
    
    def test_load_invalid_format(self):
        """Test loading file with missing fields raises error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "creds.json"
            
            with path.open("w") as f:
                json.dump({"api_key": "key"}, f)
            
            with pytest.raises(ValueError):
                load_credentials(path)


class TestSignature:
    """Tests for HMAC-SHA256 signature generation."""
    
    def test_compute_logon_signature(self):
        """Test signature computation."""
        import base64
        
        secret = base64.b64encode(b"test-secret").decode()
        
        signature = compute_logon_signature(
            api_secret=secret,
            sending_time="20240612-08:52:21.613",
            msg_seq_num="1",
            sender_comp_id="test-key",
            target_comp_id="Coinbase",
            passphrase="test-pass",
        )
        
        assert isinstance(signature, str)
        assert len(signature) == 44
        
        base64.b64decode(signature)
    
    def test_create_logon_fields(self):
        """Test creating all logon fields."""
        import base64
        
        secret = base64.b64encode(b"test-secret").decode()
        
        username, password, raw_data, raw_data_len = create_logon_fields(
            api_key="test-key",
            api_secret=secret,
            passphrase="test-pass",
            sending_time="20240612-08:52:21.613",
            msg_seq_num="1",
        )
        
        assert username == "test-key"
        assert password == "test-pass"
        assert isinstance(raw_data, str)
        assert raw_data_len == len(raw_data)
    
    def test_signature_deterministic(self):
        """Test that same inputs produce same signature."""
        import base64
        
        secret = base64.b64encode(b"test-secret").decode()
        
        kwargs = {
            "api_secret": secret,
            "sending_time": "20240612-08:52:21.613",
            "msg_seq_num": "1",
            "sender_comp_id": "test-key",
            "target_comp_id": "Coinbase",
            "passphrase": "test-pass",
        }
        
        sig1 = compute_logon_signature(**kwargs)
        sig2 = compute_logon_signature(**kwargs)
        
        assert sig1 == sig2
    
    def test_get_utc_timestamp(self):
        """Test UTC timestamp format."""
        ts = get_utc_timestamp()
        
        assert "-" in ts
        assert ":" in ts
        assert "." in ts
        assert len(ts) == 21
    
    def test_verify_signature_timestamp_valid(self):
        """Test verifying a valid timestamp."""
        ts = get_utc_timestamp()
        assert verify_signature_timestamp(ts) is True
    
    def test_verify_signature_timestamp_invalid(self):
        """Test verifying an old timestamp."""
        old_ts = "20200101-00:00:00.000"
        assert verify_signature_timestamp(old_ts) is False


class TestL3OrderBook:
    """Tests for L3 order book."""
    
    def test_l3_book_creation(self):
        """Test creating L3 order book."""
        from coinbase.models.order_book import L3OrderBook, L3Order
        
        book = L3OrderBook("BTC-USD")
        assert book.symbol == "BTC-USD"
        assert book.order_count == 0
    
    def test_l3_book_add_order(self):
        """Test adding orders to L3 book."""
        from coinbase.models.order_book import L3OrderBook, L3Order
        
        book = L3OrderBook("BTC-USD")
        
        order = L3Order(
            order_id="order-1",
            price=50000.0,
            size=1.0,
            side="0",
        )
        book.add_order(order)
        
        assert book.order_count == 1
        assert book.get_order("order-1") == order
    
    def test_l3_book_remove_order(self):
        """Test removing orders from L3 book."""
        from coinbase.models.order_book import L3OrderBook, L3Order
        
        book = L3OrderBook("BTC-USD")
        
        order = L3Order("order-1", 50000.0, 1.0, "0")
        book.add_order(order)
        
        removed = book.remove_order("order-1")
        
        assert removed == order
        assert book.order_count == 0
    
    def test_l3_book_to_l2(self):
        """Test converting L3 to L2 view."""
        from coinbase.models.order_book import L3OrderBook, L3Order
        
        book = L3OrderBook("BTC-USD")
        
        book.add_order(L3Order("o1", 50000.0, 1.0, "0"))
        book.add_order(L3Order("o2", 50000.0, 2.0, "0"))
        book.add_order(L3Order("o3", 50100.0, 1.5, "1"))
        
        l2 = book.to_l2()
        
        assert l2.best_bid().price == 50000.0
        assert l2.best_bid().size == 3.0
        assert l2.best_ask().price == 50100.0
        assert l2.best_ask().size == 1.5
    
    def test_l3_book_queue_position(self):
        """Test getting queue position."""
        from coinbase.models.order_book import L3OrderBook, L3Order
        
        book = L3OrderBook("BTC-USD")
        
        book.add_order(L3Order("o1", 50000.0, 1.0, "0"))
        book.add_order(L3Order("o2", 50000.0, 2.0, "0"))
        book.add_order(L3Order("o3", 50000.0, 3.0, "0"))
        
        assert book.queue_position("o1") == 0
        assert book.queue_position("o2") == 1
        assert book.queue_position("o3") == 2


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
