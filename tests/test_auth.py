"""Tests for Ed25519 authentication module."""

import tempfile
from pathlib import Path

import pytest

from binance.auth.ed25519_keys import (
    generate_key_pair,
    get_public_key_pem,
    load_private_key,
    load_public_key,
)
from binance.auth.signature import logon_raw_data, verify_signature_computation


class TestEd25519Keys:
    """Tests for Ed25519 key generation and loading."""
    
    def test_generate_key_pair(self):
        """Test key pair generation creates valid files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            private_path = Path(tmpdir) / "private_key.pem"
            public_path = Path(tmpdir) / "public_key.pem"
            
            private_key, public_key = generate_key_pair(private_path, public_path)
            
            assert private_path.exists()
            assert public_path.exists()
            assert private_key is not None
            assert public_key is not None
    
    def test_load_private_key(self):
        """Test loading a generated private key."""
        with tempfile.TemporaryDirectory() as tmpdir:
            private_path = Path(tmpdir) / "private_key.pem"
            public_path = Path(tmpdir) / "public_key.pem"
            
            original_private, _ = generate_key_pair(private_path, public_path)
            loaded_private = load_private_key(private_path)
            
            test_data = b"test message"
            original_sig = original_private.sign(test_data)
            loaded_sig = loaded_private.sign(test_data)
            
            original_private.public_key().verify(original_sig, test_data)
            loaded_private.public_key().verify(loaded_sig, test_data)
    
    def test_load_public_key(self):
        """Test loading a generated public key."""
        with tempfile.TemporaryDirectory() as tmpdir:
            private_path = Path(tmpdir) / "private_key.pem"
            public_path = Path(tmpdir) / "public_key.pem"
            
            private_key, _ = generate_key_pair(private_path, public_path)
            loaded_public = load_public_key(public_path)
            
            test_data = b"test message"
            signature = private_key.sign(test_data)
            loaded_public.verify(signature, test_data)
    
    def test_get_public_key_pem(self):
        """Test extracting public key PEM from private key."""
        with tempfile.TemporaryDirectory() as tmpdir:
            private_path = Path(tmpdir) / "private_key.pem"
            public_path = Path(tmpdir) / "public_key.pem"
            
            private_key, _ = generate_key_pair(private_path, public_path)
            
            pem_str = get_public_key_pem(private_key)
            
            assert "-----BEGIN PUBLIC KEY-----" in pem_str
            assert "-----END PUBLIC KEY-----" in pem_str
    
    def test_load_private_key_file_not_found(self):
        """Test that loading non-existent key raises error."""
        with pytest.raises(FileNotFoundError):
            load_private_key("/nonexistent/path/key.pem")


class TestSignature:
    """Tests for FIX logon signature generation."""
    
    def test_verify_signature_computation(self):
        """Verify signature matches Binance's official test vector."""
        assert verify_signature_computation() is True
    
    def test_logon_raw_data_format(self):
        """Test that logon_raw_data returns base64 string."""
        with tempfile.TemporaryDirectory() as tmpdir:
            private_path = Path(tmpdir) / "private_key.pem"
            public_path = Path(tmpdir) / "public_key.pem"
            
            private_key, _ = generate_key_pair(private_path, public_path)
            
            result = logon_raw_data(
                private_key=private_key,
                sender_comp_id='TESTSENDER',
                target_comp_id='SPOT',
                msg_seq_num='1',
                sending_time='20240612-08:52:21.613',
            )
            
            assert isinstance(result, str)
            assert len(result) == 88
    
    def test_logon_raw_data_deterministic(self):
        """Test that same inputs produce same signature."""
        with tempfile.TemporaryDirectory() as tmpdir:
            private_path = Path(tmpdir) / "private_key.pem"
            public_path = Path(tmpdir) / "public_key.pem"
            
            private_key, _ = generate_key_pair(private_path, public_path)
            
            kwargs = {
                'private_key': private_key,
                'sender_comp_id': 'TESTSENDER',
                'target_comp_id': 'SPOT',
                'msg_seq_num': '1',
                'sending_time': '20240612-08:52:21.613',
            }
            
            result1 = logon_raw_data(**kwargs)
            result2 = logon_raw_data(**kwargs)
            
            assert result1 == result2


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
