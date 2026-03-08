"""
Base FIX 5.0 Application class for Coinbase Exchange API sessions.

Provides common functionality for HMAC-SHA256 authentication, heartbeat handling,
and message processing shared across all session types.

Key differences from FIX 4.4 (Binance):
- BeginString is FIXT.1.1 (session layer)
- DefaultApplVerID (1137) specifies application version (FIX.5.0)
- Uses HMAC-SHA256 instead of Ed25519 for authentication
- Native SSL/TLS support (no stunnel required)
"""

import logging
from abc import ABC, abstractmethod
from enum import Enum
from typing import Callable, Optional

import quickfix as fix
import quickfix50 as fix50

from coinbase.auth import CoinbaseCredentials, compute_logon_signature


logger = logging.getLogger(__name__)


class SessionType(Enum):
    """Coinbase FIX session types."""
    ORDER_ENTRY = "oe"
    MARKET_DATA = "md"
    DROP_COPY = "dc"


class CoinbaseFixApplication(fix.Application, ABC):
    """
    Base QuickFIX Application for Coinbase FIX 5.0 API.
    
    Handles HMAC-SHA256 authentication, heartbeat management, and provides
    hooks for subclasses to implement session-specific logic.
    
    Attributes:
        credentials: Coinbase API credentials (key, secret, passphrase)
        session_type: Type of FIX session (OE, MD, DC)
    """
    
    TARGET_COMP_ID = "Coinbase"
    
    def __init__(
        self,
        credentials: CoinbaseCredentials,
        session_type: SessionType,
        on_logon: Optional[Callable[["fix.SessionID"], None]] = None,
        on_logout: Optional[Callable[["fix.SessionID"], None]] = None,
    ):
        """
        Initialize the Coinbase FIX Application.
        
        Args:
            credentials: Coinbase API credentials
            session_type: Type of session (ORDER_ENTRY, MARKET_DATA, DROP_COPY)
            on_logon: Optional callback when logon succeeds
            on_logout: Optional callback when logout occurs
        """
        super().__init__()
        
        self.credentials = credentials
        self.session_type = session_type
        
        self._on_logon_callback = on_logon
        self._on_logout_callback = on_logout
        self._session_id: Optional[fix.SessionID] = None
        self._logged_in = False
    
    @property
    def is_logged_in(self) -> bool:
        """Check if session is currently logged in."""
        return self._logged_in
    
    @property
    def session_id(self) -> Optional["fix.SessionID"]:
        """Get the current session ID."""
        return self._session_id
    
    def onCreate(self, sessionID: "fix.SessionID") -> None:
        """Called when session is created."""
        self._session_id = sessionID
        logger.info(f"Session created: {sessionID}")
    
    def onLogon(self, sessionID: "fix.SessionID") -> None:
        """Called when logon is successful."""
        self._logged_in = True
        logger.info(f"Logged in to Coinbase FIX session: {sessionID}")
        
        if self._on_logon_callback:
            self._on_logon_callback(sessionID)
        
        self._on_logon_success(sessionID)
    
    def onLogout(self, sessionID: "fix.SessionID") -> None:
        """Called when logout occurs."""
        self._logged_in = False
        logger.info(f"Logged out from Coinbase FIX session: {sessionID}")
        
        if self._on_logout_callback:
            self._on_logout_callback(sessionID)
    
    def toAdmin(self, message: "fix.Message", sessionID: "fix.SessionID") -> None:
        """
        Called before sending admin messages.
        
        Intercepts Logon<A> messages to add HMAC-SHA256 signature authentication.
        """
        msg_type = fix.MsgType()
        message.getHeader().getField(msg_type)
        
        if msg_type.getValue() == fix.MsgType_Logon:
            self._sign_logon_message(message)
            logger.debug("Signed Logon message with HMAC-SHA256")
    
    def fromAdmin(self, message: "fix.Message", sessionID: "fix.SessionID") -> None:
        """Called when receiving admin messages."""
        msg_type = fix.MsgType()
        message.getHeader().getField(msg_type)
        
        msg_type_value = msg_type.getValue()
        
        if msg_type_value == fix.MsgType_Reject:
            self._handle_reject(message)
        elif msg_type_value == fix.MsgType_Logout:
            self._handle_logout_message(message)
    
    def toApp(self, message: "fix.Message", sessionID: "fix.SessionID") -> None:
        """Called before sending application messages."""
        logger.debug(f"Sending: {message}")
    
    def fromApp(self, message: "fix.Message", sessionID: "fix.SessionID") -> None:
        """Called when receiving application messages."""
        self._handle_application_message(message, sessionID)
    
    def _sign_logon_message(self, message: "fix.Message") -> None:
        """Add HMAC-SHA256 signature to Logon message."""
        sending_time = fix.SendingTime()
        message.getHeader().getField(sending_time)
        sending_time_str = sending_time.getString()
        
        msg_seq_num = fix.MsgSeqNum()
        message.getHeader().getField(msg_seq_num)
        msg_seq_num_str = str(msg_seq_num.getValue())
        
        signature = compute_logon_signature(
            api_secret=self.credentials.api_secret,
            sending_time=sending_time_str,
            msg_seq_num=msg_seq_num_str,
            sender_comp_id=self.credentials.api_key,
            target_comp_id=self.TARGET_COMP_ID,
            passphrase=self.credentials.passphrase,
        )
        
        message.setField(fix.Username(self.credentials.api_key))
        message.setField(fix.Password(self.credentials.passphrase))
        message.setField(fix.RawDataLength(len(signature)))
        message.setField(fix.RawData(signature))
        message.setField(fix.EncryptMethod(0))
        
        message.setField(fix.ResetSeqNumFlag(True))
    
    def _handle_reject(self, message: "fix.Message") -> None:
        """Handle Reject<3> messages."""
        text = ""
        ref_seq_num = ""
        ref_tag_id = ""
        
        try:
            text_field = fix.Text()
            message.getField(text_field)
            text = text_field.getValue()
        except fix.FieldNotFound:
            pass
        
        try:
            ref_seq_field = fix.RefSeqNum()
            message.getField(ref_seq_field)
            ref_seq_num = str(ref_seq_field.getValue())
        except fix.FieldNotFound:
            pass
        
        try:
            ref_tag_field = fix.RefTagID()
            message.getField(ref_tag_field)
            ref_tag_id = str(ref_tag_field.getValue())
        except fix.FieldNotFound:
            pass
        
        logger.error(
            f"Reject received - Text: {text}, RefSeqNum: {ref_seq_num}, "
            f"RefTagID: {ref_tag_id}"
        )
    
    def _handle_logout_message(self, message: "fix.Message") -> None:
        """Handle Logout<5> messages."""
        text = ""
        try:
            text_field = fix.Text()
            message.getField(text_field)
            text = text_field.getValue()
        except fix.FieldNotFound:
            pass
        
        logger.info(f"Logout message: {text}")
    
    def send_message(self, message: "fix.Message") -> bool:
        """
        Send a FIX message on this session.
        
        Args:
            message: The FIX message to send
            
        Returns:
            True if message was sent successfully
        """
        if not self._session_id:
            logger.error("Cannot send message: no active session")
            return False
        
        return fix.Session.sendToTarget(message, self._session_id)
    
    @abstractmethod
    def _on_logon_success(self, sessionID: "fix.SessionID") -> None:
        """
        Called after successful logon.
        
        Subclasses should implement session-specific initialization here.
        """
        pass
    
    @abstractmethod
    def _handle_application_message(
        self, message: "fix.Message", sessionID: "fix.SessionID"
    ) -> None:
        """
        Handle incoming application messages.
        
        Subclasses should implement message-specific handling here.
        """
        pass
