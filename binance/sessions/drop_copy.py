"""
Binance FIX Drop Copy Session Handler.

Handles execution report monitoring from the Binance FIX Drop Copy API.
Drop Copy sessions receive all account execution reports with 1-second delay.
"""

import logging
from typing import Callable, List, Optional

import quickfix as fix

from binance.models import ExecutionReport
from binance.sessions.base import BinanceFixApplication, SessionType, MessageHandling


logger = logging.getLogger(__name__)


class DropCopyApplication(BinanceFixApplication):
    """
    FIX Application for Binance Drop Copy sessions.
    
    Drop Copy sessions provide a read-only feed of all account execution reports.
    Data is delayed by 1 second compared to Order Entry sessions.
    
    Use cases:
    - Reconciliation and auditing
    - Backup execution monitoring
    - Building trade history
    - Risk management monitoring
    
    Attributes:
        execution_reports: List of all received execution reports
    """
    
    def __init__(
        self,
        api_key: str,
        private_key_path: str,
        sender_comp_id: str,
        on_execution: Optional[Callable[[ExecutionReport], None]] = None,
        on_logon: Optional[Callable[["fix.SessionID"], None]] = None,
        on_logout: Optional[Callable[["fix.SessionID"], None]] = None,
    ):
        """
        Initialize Drop Copy Application.
        
        Args:
            api_key: Binance API key (FIX_API or FIX_API_READ_ONLY permission)
            private_key_path: Path to Ed25519 private key
            sender_comp_id: Unique session identifier
            on_execution: Callback for each execution report
            on_logon: Callback when logon succeeds
            on_logout: Callback when logout occurs
        """
        super().__init__(
            api_key=api_key,
            private_key_path=private_key_path,
            sender_comp_id=sender_comp_id,
            session_type=SessionType.DROP_COPY,
            message_handling=MessageHandling.SEQUENTIAL,
            on_logon=on_logon,
            on_logout=on_logout,
        )
        
        self.execution_reports: List[ExecutionReport] = []
        self._on_execution = on_execution
    
    def _on_logon_success(self, sessionID: "fix.SessionID") -> None:
        """Called after successful logon."""
        logger.info(
            "Drop Copy session ready - receiving execution reports "
            "(1 second delay)"
        )
    
    def _handle_application_message(
        self, message: "fix.Message", sessionID: "fix.SessionID"
    ) -> None:
        """Route incoming application messages."""
        msg_type = fix.MsgType()
        message.getHeader().getField(msg_type)
        msg_type_value = msg_type.getValue()
        
        if msg_type_value == fix.MsgType_ExecutionReport:
            self._handle_execution_report(message)
        elif msg_type_value == fix.MsgType_ListStatus:
            self._handle_list_status(message)
        else:
            logger.debug(f"Unhandled message type: {msg_type_value}")
    
    def _handle_execution_report(self, message: "fix.Message") -> None:
        """Handle ExecutionReport<8> message."""
        exec_report = ExecutionReport.from_fix_message(message)
        self.execution_reports.append(exec_report)
        
        logger.info(
            f"[DropCopy] ExecutionReport: {exec_report.symbol} "
            f"{exec_report.exec_type.name} {exec_report.ord_status.name} "
            f"cl_ord_id={exec_report.cl_ord_id} "
            f"cum_qty={exec_report.cum_qty} avg_px={exec_report.avg_px}"
        )
        
        if self._on_execution:
            self._on_execution(exec_report)
    
    def _handle_list_status(self, message: "fix.Message") -> None:
        """Handle ListStatus<N> message for OCO/OTO orders."""
        list_id = ""
        list_status_type = ""
        
        try:
            list_id_field = fix.ListID()
            message.getField(list_id_field)
            list_id = list_id_field.getValue()
        except fix.FieldNotFound:
            pass
        
        try:
            status_field = fix.ListStatusType()
            message.getField(status_field)
            list_status_type = str(status_field.getValue())
        except fix.FieldNotFound:
            pass
        
        logger.info(f"[DropCopy] ListStatus: id={list_id} status={list_status_type}")
    
    def get_executions_by_symbol(self, symbol: str) -> List[ExecutionReport]:
        """Get all execution reports for a symbol."""
        return [
            report for report in self.execution_reports
            if report.symbol == symbol
        ]
    
    def get_executions_by_order(self, cl_ord_id: str) -> List[ExecutionReport]:
        """Get all execution reports for an order."""
        return [
            report for report in self.execution_reports
            if report.cl_ord_id == cl_ord_id
        ]
    
    def get_fills(self) -> List[ExecutionReport]:
        """Get all fill execution reports."""
        return [
            report for report in self.execution_reports
            if report.is_fill or report.is_partial_fill
        ]
    
    def get_total_fills_value(self, symbol: Optional[str] = None) -> float:
        """
        Calculate total value of all fills.
        
        Args:
            symbol: Optional filter by symbol
            
        Returns:
            Total fill value (sum of last_px * last_qty)
        """
        total = 0.0
        for report in self.execution_reports:
            if report.is_fill or report.is_partial_fill:
                if symbol is None or report.symbol == symbol:
                    total += report.last_px * report.last_qty
        return total
    
    def clear_history(self) -> None:
        """Clear execution report history."""
        self.execution_reports.clear()
        logger.info("Cleared execution report history")
