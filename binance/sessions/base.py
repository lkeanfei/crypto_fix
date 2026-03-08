"""
Base FIX Application class for Binance API sessions.

Provides common functionality for authentication, heartbeat handling,
and message processing that is shared across all session types.
"""

import logging
from abc import ABC, abstractmethod
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

import quickfix as fix

from binance.auth import load_private_key, logon_raw_data


logger = logging.getLogger(__name__)


class SessionType(Enum):
    """Binance FIX session types."""
    ORDER_ENTRY = "oe"
    MARKET_DATA = "md"
    DROP_COPY = "dc"


class MessageHandling(Enum):
    """Message processing order modes."""
    UNORDERED = 1
    SEQUENTIAL = 2


class BinanceFixApplication(fix.Application, ABC):
    """
    Base QuickFIX Application for Binance FIX API.
    
    Handles Ed25519 authentication, heartbeat management, and provides
    hooks for subclasses to implement session-specific logic.
    
    Attributes:
        api_key: Binance API key with FIX_API permission
        private_key: Ed25519 private key for signing
        sender_comp_id: Unique session identifier
        session_type: Type of FIX session (OE, MD, DC)
    """
    
    def __init__(
        self,
        api_key: str,
        private_key_path: str,
        sender_comp_id: str,
        session_type: SessionType,
        message_handling: MessageHandling = MessageHandling.SEQUENTIAL,
        on_logon: Optional[Callable[["fix.SessionID"], None]] = None,
        on_logout: Optional[Callable[["fix.SessionID"], None]] = None,
    ):
        """
        Initialize the Binance FIX Application.
        
        Args:
            api_key: Binance API key with FIX_API or FIX_API_READ_ONLY permission
            private_key_path: Path to Ed25519 private key PEM file
            sender_comp_id: Unique identifier for this session (1-8 alphanumeric chars)
            session_type: Type of session (ORDER_ENTRY, MARKET_DATA, DROP_COPY)
            message_handling: Message processing order (SEQUENTIAL recommended)
            on_logon: Optional callback when logon succeeds
            on_logout: Optional callback when logout occurs
        """
        super().__init__()
        
        self.api_key = api_key
        self.private_key = load_private_key(private_key_path)
        self.sender_comp_id = sender_comp_id
        self.session_type = session_type
        self.message_handling = message_handling
        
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
        logger.info(f"Logged in to FIX session: {sessionID}")
        
        if self._on_logon_callback:
            self._on_logon_callback(sessionID)
        
        self._on_logon_success(sessionID)
    
    def onLogout(self, sessionID: "fix.SessionID") -> None:
        """Called when logout occurs."""
        self._logged_in = False
        logger.info(f"Logged out from FIX session: {sessionID}")
        
        if self._on_logout_callback:
            self._on_logout_callback(sessionID)
    
    def toAdmin(self, message: "fix.Message", sessionID: "fix.SessionID") -> None:
        """
        Called before sending admin messages.
        
        Intercepts Logon<A> messages to add Ed25519 signature authentication.
        """
        msg_type = fix.MsgType()
        message.getHeader().getField(msg_type)
        
        if msg_type.getValue() == fix.MsgType_Logon:
            self._sign_logon_message(message)
            logger.debug("Signed Logon message with Ed25519")
    
    def fromAdmin(self, message: "fix.Message", sessionID: "fix.SessionID") -> None:
        """Called when receiving admin messages."""
        msg_type = fix.MsgType()
        message.getHeader().getField(msg_type)
        
        msg_type_value = msg_type.getValue()
        
        if msg_type_value == fix.MsgType_Reject:
            self._handle_reject(message)
        elif msg_type_value == fix.MsgType_Logout:
            self._handle_logout_message(message)
        elif msg_type_value == "B":  # News message
            self._handle_news(message)
    
    def toApp(self, message: "fix.Message", sessionID: "fix.SessionID") -> None:
        """Called before sending application messages."""
        logger.debug(f"Sending: {message}")
    
    def fromApp(self, message: "fix.Message", sessionID: "fix.SessionID") -> None:
        """Called when receiving application messages."""
        self._handle_application_message(message, sessionID)
    
    def _sign_logon_message(self, message: "fix.Message") -> None:
        """Add Ed25519 signature to Logon message."""
        sending_time = fix.SendingTime()
        message.getHeader().getField(sending_time)
        sending_time_str = sending_time.getString()
        
        msg_seq_num = fix.MsgSeqNum()
        message.getHeader().getField(msg_seq_num)
        msg_seq_num_str = str(msg_seq_num.getValue())
        
        raw_data = logon_raw_data(
            private_key=self.private_key,
            sender_comp_id=self.sender_comp_id,
            target_comp_id="SPOT",
            msg_seq_num=msg_seq_num_str,
            sending_time=sending_time_str,
        )
        
        message.setField(fix.Username(self.api_key))
        message.setField(fix.RawDataLength(len(raw_data)))
        message.setField(fix.RawData(raw_data))
        message.setField(fix.ResetSeqNumFlag(True))
        message.setField(fix.EncryptMethod(0))
        message.setField(fix.IntField(25035, self.message_handling.value))
        
        if self.session_type == SessionType.DROP_COPY:
            message.setField(fix.BooleanField(9406, True))
    
    def _handle_reject(self, message: "fix.Message") -> None:
        """Handle Reject<3> messages."""
        text = ""
        error_code = ""
        
        try:
            text_field = fix.Text()
            message.getField(text_field)
            text = text_field.getValue()
        except fix.FieldNotFound:
            pass
        
        try:
            error_code_field = fix.IntField(25016)
            message.getField(error_code_field)
            error_code = str(error_code_field.getValue())
        except fix.FieldNotFound:
            pass
        
        logger.error(f"Reject received - Text: {text}, ErrorCode: {error_code}")
    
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
    
    def _handle_news(self, message: "fix.Message") -> None:
        """Handle News<B> messages (maintenance notifications)."""
        headline = ""
        try:
            headline_field = fix.Headline()
            message.getField(headline_field)
            headline = headline_field.getValue()
        except fix.FieldNotFound:
            pass
        
        logger.warning(f"NEWS: {headline}")
    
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
