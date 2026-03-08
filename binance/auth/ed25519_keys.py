"""
Ed25519 key generation and management for Binance FIX API authentication.

Binance FIX sessions only support Ed25519 keys. This module provides utilities
to generate key pairs and load existing keys for signing logon requests.
"""

from pathlib import Path
from typing import Union

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
    load_pem_public_key,
)


def generate_key_pair(
    private_key_path: Union[str, Path],
    public_key_path: Union[str, Path],
) -> tuple[Ed25519PrivateKey, Ed25519PublicKey]:
    """
    Generate a new Ed25519 key pair and save to files.
    
    The public key should be registered with Binance at:
    - Production: binance.com API settings
    - Testnet: testnet.binance.vision
    
    Args:
        private_key_path: Path to save the private key (PEM format, PKCS8)
        public_key_path: Path to save the public key (PEM format)
        
    Returns:
        Tuple of (private_key, public_key) objects
    """
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()
    
    private_key_path = Path(private_key_path)
    public_key_path = Path(public_key_path)
    
    private_key_path.parent.mkdir(parents=True, exist_ok=True)
    public_key_path.parent.mkdir(parents=True, exist_ok=True)
    
    private_pem = private_key.private_bytes(
        encoding=Encoding.PEM,
        format=PrivateFormat.PKCS8,
        encryption_algorithm=NoEncryption(),
    )
    
    public_pem = public_key.public_bytes(
        encoding=Encoding.PEM,
        format=PublicFormat.SubjectPublicKeyInfo,
    )
    
    private_key_path.write_bytes(private_pem)
    public_key_path.write_bytes(public_pem)
    
    return private_key, public_key


def load_private_key(path: Union[str, Path]) -> Ed25519PrivateKey:
    """
    Load an Ed25519 private key from a PEM file.
    
    Args:
        path: Path to the private key file
        
    Returns:
        Ed25519PrivateKey object for signing
        
    Raises:
        FileNotFoundError: If the key file doesn't exist
        ValueError: If the key is not a valid Ed25519 private key
    """
    path = Path(path)
    key_data = path.read_bytes()
    
    private_key = load_pem_private_key(data=key_data, password=None)
    
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ValueError(
            f"Expected Ed25519 private key, got {type(private_key).__name__}. "
            "Binance FIX API only supports Ed25519 keys."
        )
    
    return private_key


def load_public_key(path: Union[str, Path]) -> Ed25519PublicKey:
    """
    Load an Ed25519 public key from a PEM file.
    
    Args:
        path: Path to the public key file
        
    Returns:
        Ed25519PublicKey object
        
    Raises:
        FileNotFoundError: If the key file doesn't exist
        ValueError: If the key is not a valid Ed25519 public key
    """
    path = Path(path)
    key_data = path.read_bytes()
    
    public_key = load_pem_public_key(data=key_data)
    
    if not isinstance(public_key, Ed25519PublicKey):
        raise ValueError(
            f"Expected Ed25519 public key, got {type(public_key).__name__}. "
            "Binance FIX API only supports Ed25519 keys."
        )
    
    return public_key


def get_public_key_pem(private_key: Ed25519PrivateKey) -> str:
    """
    Get the public key PEM string from a private key.
    
    This is useful for registering the public key with Binance.
    
    Args:
        private_key: Ed25519 private key
        
    Returns:
        Public key in PEM format as a string
    """
    public_key = private_key.public_key()
    public_pem = public_key.public_bytes(
        encoding=Encoding.PEM,
        format=PublicFormat.SubjectPublicKeyInfo,
    )
    return public_pem.decode("ascii")
