"""
FIX Logon signature generation for Coinbase API authentication.

Coinbase uses HMAC-SHA256 for signing FIX messages. The signature is computed
over a prehash string and the result is base64-encoded.

Prehash format for Coinbase Exchange:
    {SendingTime}{MsgType}{MsgSeqNum}{SenderCompID}{TargetCompID}{Passphrase}
    
All fields concatenated with no separator (empty string join).
"""

import base64
import hashlib
import hmac
from datetime import datetime, timezone
from typing import Tuple


def compute_logon_signature(
    api_secret: str,
    sending_time: str,
    msg_seq_num: str,
    sender_comp_id: str,
    target_comp_id: str,
    passphrase: str,
) -> str:
    """
    Compute the HMAC-SHA256 signature for FIX Logon message.
    
    Args:
        api_secret: Base64-encoded API secret from Coinbase
        sending_time: SendingTime field value (YYYYMMDD-HH:MM:SS.sss format)
        msg_seq_num: Message sequence number
        sender_comp_id: SenderCompID (API key)
        target_comp_id: TargetCompID (usually 'Coinbase')
        passphrase: API passphrase
        
    Returns:
        Base64-encoded signature for RawData (96) field
        
    Example:
        >>> signature = compute_logon_signature(
        ...     api_secret="your-base64-secret",
        ...     sending_time="20240612-08:52:21.613",
        ...     msg_seq_num="1",
        ...     sender_comp_id="your-api-key",
        ...     target_comp_id="Coinbase",
        ...     passphrase="your-passphrase",
        ... )
    """
    prehash = ''.join([
        sending_time,
        'A',
        msg_seq_num,
        sender_comp_id,
        target_comp_id,
        passphrase,
    ])
    
    secret_decoded = base64.b64decode(api_secret)
    
    signature = hmac.new(
        key=secret_decoded,
        msg=prehash.encode('utf-8'),
        digestmod=hashlib.sha256,
    )
    
    return base64.b64encode(signature.digest()).decode('ascii')


def create_logon_fields(
    api_key: str,
    api_secret: str,
    passphrase: str,
    sending_time: str,
    msg_seq_num: str,
    target_comp_id: str = "Coinbase",
) -> Tuple[str, str, str, int]:
    """
    Create all authentication fields needed for FIX Logon message.
    
    Args:
        api_key: Coinbase API key
        api_secret: Base64-encoded API secret
        passphrase: API passphrase
        sending_time: SendingTime value
        msg_seq_num: Message sequence number
        target_comp_id: Target identifier (default: 'Coinbase')
        
    Returns:
        Tuple of (username, password, raw_data, raw_data_length)
        - username (553): API key
        - password (554): Passphrase
        - raw_data (96): Signature
        - raw_data_length (95): Length of signature
    """
    signature = compute_logon_signature(
        api_secret=api_secret,
        sending_time=sending_time,
        msg_seq_num=msg_seq_num,
        sender_comp_id=api_key,
        target_comp_id=target_comp_id,
        passphrase=passphrase,
    )
    
    return (
        api_key,
        passphrase,
        signature,
        len(signature),
    )


def get_utc_timestamp() -> str:
    """
    Get current UTC timestamp in FIX format.
    
    Returns:
        Timestamp in YYYYMMDD-HH:MM:SS.sss format
    """
    now = datetime.now(timezone.utc)
    return now.strftime("%Y%m%d-%H:%M:%S.") + f"{now.microsecond // 1000:03d}"


def verify_signature_timestamp(sending_time: str, max_drift_seconds: int = 5) -> bool:
    """
    Verify that a SendingTime is within acceptable drift of current time.
    
    Coinbase rejects messages where SendingTime differs from server time
    by more than 5 seconds.
    
    Args:
        sending_time: Timestamp to verify
        max_drift_seconds: Maximum allowed drift (default: 5)
        
    Returns:
        True if timestamp is within acceptable range
    """
    try:
        if '.' in sending_time:
            dt = datetime.strptime(sending_time, "%Y%m%d-%H:%M:%S.%f")
        else:
            dt = datetime.strptime(sending_time, "%Y%m%d-%H:%M:%S")
        
        dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        diff = abs((now - dt).total_seconds())
        
        return diff <= max_drift_seconds
    except ValueError:
        return False
