"""
FIX Logon signature generation for Binance API authentication.

The signature algorithm follows the exact specification from Binance FIX API docs.
The payload is constructed by joining specific fields with SOH (ASCII 1) delimiter.
"""

import base64

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def logon_raw_data(
    private_key: Ed25519PrivateKey,
    sender_comp_id: str,
    target_comp_id: str,
    msg_seq_num: str,
    sending_time: str,
) -> str:
    """
    Compute the RawData (96) field value for FIX Logon<A> message.
    
    The signature payload is constructed by concatenating fields with SOH (chr(1))
    in this exact order:
    1. MsgType (35) = 'A'
    2. SenderCompID (49)
    3. TargetCompID (56)
    4. MsgSeqNum (34)
    5. SendingTime (52)
    
    Args:
        private_key: Ed25519 private key for signing
        sender_comp_id: SenderCompID (49) - unique session identifier
        target_comp_id: TargetCompID (56) - always 'SPOT' for Binance
        msg_seq_num: MsgSeqNum (34) - message sequence number (usually '1' for logon)
        sending_time: SendingTime (52) - UTC timestamp without 'SendingTime=' prefix
        
    Returns:
        Base64-encoded signature string for RawData (96) field
        
    Example:
        >>> raw_data = logon_raw_data(
        ...     private_key,
        ...     sender_comp_id='5JQmUOsm',
        ...     target_comp_id='SPOT',
        ...     msg_seq_num='1',
        ...     sending_time='20240612-08:52:21.613'
        ... )
    """
    soh = chr(1)
    
    payload = soh.join([
        'A',                # MsgType for Logon
        sender_comp_id,     # SenderCompID (49)
        target_comp_id,     # TargetCompID (56)
        msg_seq_num,        # MsgSeqNum (34)
        sending_time,       # SendingTime (52)
    ])
    
    signature = private_key.sign(payload.encode('ASCII'))
    
    return base64.b64encode(signature).decode('ASCII')


def verify_signature_computation() -> bool:
    """
    Verify the signature computation against Binance's test vector.
    
    Test values from official Binance FIX API documentation:
    - MsgType (35): A
    - SenderCompID (49): EXAMPLE
    - TargetCompID (56): SPOT
    - MsgSeqNum (34): 1
    - SendingTime (52): 20240627-11:17:25.223
    
    Expected signature:
    4MHXelVVcpkdwuLbl6n73HQUXUf1dse2PCgT1DYqW9w8AVZ1RACFGM+5UdlGPrQHrgtS3CvsRURC1oj73j8gCA==
    
    Returns:
        True if signature matches expected value
    """
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    
    test_private_key_pem = b"""-----BEGIN PRIVATE KEY-----
MC4CAQAwBQYDK2VwBCIEIIJEYWtGBrhACmb9Dvy+qa8WEf0lQOl1s4CLIAB9m89u
-----END PRIVATE KEY-----"""
    
    private_key = load_pem_private_key(data=test_private_key_pem, password=None)
    
    result = logon_raw_data(
        private_key=private_key,
        sender_comp_id='EXAMPLE',
        target_comp_id='SPOT',
        msg_seq_num='1',
        sending_time='20240627-11:17:25.223',
    )
    
    expected = '4MHXelVVcpkdwuLbl6n73HQUXUf1dse2PCgT1DYqW9w8AVZ1RACFGM+5UdlGPrQHrgtS3CvsRURC1oj73j8gCA=='
    
    return result == expected


if __name__ == '__main__':
    if verify_signature_computation():
        print("Signature computation verified successfully!")
    else:
        print("ERROR: Signature computation does not match expected value!")
