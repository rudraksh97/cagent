"""
Human-in-the-Loop (HITL) capabilities for AI workflows
Enables human intervention, approval, and input during workflow execution
"""

import json
import logging
import time
import asyncio
from typing import Dict, Any, List, Optional, Union, Callable
from dataclasses import dataclass, asdict
from enum import Enum
import threading
from datetime import datetime, timedelta
import uuid

logger = logging.getLogger(__name__)

class HITLRequestType(Enum):
    APPROVAL = "approval"
    INPUT = "input"
    CHOICE = "choice"
    REVIEW = "review"
    CONFIRMATION = "confirmation"
    FEEDBACK = "feedback"

class HITLStatus(Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"

@dataclass
class HITLRequest:
    id: str
    request_type: HITLRequestType
    title: str
    description: str
    context: Dict[str, Any]
    options: Optional[List[str]] = None
    default_value: Optional[Any] = None
    timeout_seconds: Optional[int] = None
    required: bool = True
    created_at: float = None
    expires_at: Optional[float] = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = time.time()
        if self.timeout_seconds and self.expires_at is None:
            self.expires_at = self.created_at + self.timeout_seconds

@dataclass
class HITLResponse:
    request_id: str
    status: HITLStatus
    value: Optional[Any] = None
    feedback: Optional[str] = None
    responded_at: Optional[float] = None
    response_time: Optional[float] = None
    
    def __post_init__(self):
        if self.responded_at is None:
            self.responded_at = time.time()

class HITLInterface:
    """Abstract interface for human interaction"""
    
    async def present_request(self, request: HITLRequest) -> HITLResponse:
        """Present a request to the human and get response"""
        raise NotImplementedError
    
    def is_available(self) -> bool:
        """Check if human is available for interaction"""
        return True

class ConsoleHITLInterface(HITLInterface):
    """Console-based human interaction interface"""
    
    def __init__(self):
        self.input_lock = threading.Lock()
    
    async def present_request(self, request: HITLRequest) -> HITLResponse:
        """Present request via console interface"""
        with self.input_lock:
            print("\n" + "="*60)
            print(f"🔔 HUMAN INPUT REQUIRED")
            print("="*60)
            print(f"Title: {request.title}")
            print(f"Description: {request.description}")
            
            if request.context:
                print(f"\nContext:")
                for key, value in request.context.items():
                    print(f"  {key}: {value}")
            
            if request.timeout_seconds:
                print(f"\n⏰ Timeout: {request.timeout_seconds} seconds")
            
            try:
                if request.request_type == HITLRequestType.APPROVAL:
                    return await self._handle_approval(request)
                elif request.request_type == HITLRequestType.INPUT:
                    return await self._handle_input(request)
                elif request.request_type == HITLRequestType.CHOICE:
                    return await self._handle_choice(request)
                elif request.request_type == HITLRequestType.REVIEW:
                    return await self._handle_review(request)
                elif request.request_type == HITLRequestType.CONFIRMATION:
                    return await self._handle_confirmation(request)
                elif request.request_type == HITLRequestType.FEEDBACK:
                    return await self._handle_feedback(request)
                else:
                    return HITLResponse(
                        request_id=request.id,
                        status=HITLStatus.REJECTED,
                        feedback="Unknown request type"
                    )
            except KeyboardInterrupt:
                return HITLResponse(
                    request_id=request.id,
                    status=HITLStatus.CANCELLED,
                    feedback="Cancelled by user"
                )
    
    async def _handle_approval(self, request: HITLRequest) -> HITLResponse:
        """Handle approval request"""
        print(f"\n❓ Approve this action? (y/n/details)")
        if request.default_value:
            print(f"Default: {request.default_value}")
        
        while True:
            response = input("Your choice: ").strip().lower()
            
            if response in ['y', 'yes', 'approve']:
                return HITLResponse(
                    request_id=request.id,
                    status=HITLStatus.APPROVED,
                    value=True
                )
            elif response in ['n', 'no', 'reject']:
                feedback = input("Optional feedback: ").strip()
                return HITLResponse(
                    request_id=request.id,
                    status=HITLStatus.REJECTED,
                    value=False,
                    feedback=feedback if feedback else None
                )
            elif response in ['d', 'details']:
                print(f"\nFull context: {json.dumps(request.context, indent=2)}")
                continue
            else:
                print("Please enter 'y' (yes), 'n' (no), or 'd' (details)")
    
    async def _handle_input(self, request: HITLRequest) -> HITLResponse:
        """Handle input request"""
        print(f"\n✏️  Please provide input:")
        if request.default_value:
            print(f"Default: {request.default_value}")
        
        response = input("Your input: ").strip()
        
        if not response and request.default_value:
            response = request.default_value
        
        if not response and request.required:
            print("Input is required!")
            return await self._handle_input(request)
        
        return HITLResponse(
            request_id=request.id,
            status=HITLStatus.COMPLETED,
            value=response
        )
    
    async def _handle_choice(self, request: HITLRequest) -> HITLResponse:
        """Handle choice request"""
        print(f"\n🔢 Please select an option:")
        
        if not request.options:
            return HITLResponse(
                request_id=request.id,
                status=HITLStatus.REJECTED,
                feedback="No options provided"
            )
        
        for i, option in enumerate(request.options, 1):
            marker = " (default)" if option == request.default_value else ""
            print(f"  {i}. {option}{marker}")
        
        while True:
            try:
                response = input("Select option number: ").strip()
                
                if not response and request.default_value:
                    choice = request.default_value
                    break
                
                choice_num = int(response)
                if 1 <= choice_num <= len(request.options):
                    choice = request.options[choice_num - 1]
                    break
                else:
                    print(f"Please enter a number between 1 and {len(request.options)}")
            except ValueError:
                print("Please enter a valid number")
        
        return HITLResponse(
            request_id=request.id,
            status=HITLStatus.COMPLETED,
            value=choice
        )
    
    async def _handle_review(self, request: HITLRequest) -> HITLResponse:
        """Handle review request"""
        print(f"\n👀 Please review the following:")
        print("-" * 40)
        
        if 'content' in request.context:
            print(request.context['content'])
        
        print("-" * 40)
        print("Commands: 'approve', 'reject', 'feedback', 'details'")
        
        while True:
            response = input("Your review: ").strip().lower()
            
            if response in ['approve', 'a']:
                return HITLResponse(
                    request_id=request.id,
                    status=HITLStatus.APPROVED,
                    value=True
                )
            elif response in ['reject', 'r']:
                feedback = input("Rejection reason: ").strip()
                return HITLResponse(
                    request_id=request.id,
                    status=HITLStatus.REJECTED,
                    value=False,
                    feedback=feedback
                )
            elif response in ['feedback', 'f']:
                feedback = input("Your feedback: ").strip()
                return HITLResponse(
                    request_id=request.id,
                    status=HITLStatus.COMPLETED,
                    value=None,
                    feedback=feedback
                )
            elif response in ['details', 'd']:
                print(f"\nFull context: {json.dumps(request.context, indent=2)}")
                continue
            else:
                print("Please enter 'approve', 'reject', 'feedback', or 'details'")
    
    async def _handle_confirmation(self, request: HITLRequest) -> HITLResponse:
        """Handle confirmation request"""
        print(f"\n✅ Confirm this action? (y/n)")
        
        response = input("Confirm: ").strip().lower()
        
        if response in ['y', 'yes']:
            return HITLResponse(
                request_id=request.id,
                status=HITLStatus.APPROVED,
                value=True
            )
        else:
            return HITLResponse(
                request_id=request.id,
                status=HITLStatus.REJECTED,
                value=False
            )
    
    async def _handle_feedback(self, request: HITLRequest) -> HITLResponse:
        """Handle feedback request"""
        print(f"\n💬 Please provide feedback:")
        
        feedback = input("Your feedback: ").strip()
        
        return HITLResponse(
            request_id=request.id,
            status=HITLStatus.COMPLETED,
            value=feedback,
            feedback=feedback
        )

class WebHITLInterface(HITLInterface):
    """Web-based human interaction interface (placeholder for future implementation)"""
    
    def __init__(self, webhook_url: str = None):
        self.webhook_url = webhook_url
        self.pending_requests: Dict[str, HITLRequest] = {}
        self.responses: Dict[str, HITLResponse] = {}
    
    async def present_request(self, request: HITLRequest) -> HITLResponse:
        """Present request via web interface"""
        # This would integrate with a web interface
        # For now, fall back to console
        console_interface = ConsoleHITLInterface()
        return await console_interface.present_request(request)
    
    def submit_response(self, request_id: str, response: HITLResponse):
        """Submit response from web interface"""
        self.responses[request_id] = response

class HITLManager:
    """Manages human-in-the-loop interactions"""
    
    def __init__(self, interface: HITLInterface = None, default_timeout: int = 300):
        self.interface = interface or ConsoleHITLInterface()
        self.default_timeout = default_timeout
        self.pending_requests: Dict[str, HITLRequest] = {}
        self.completed_requests: Dict[str, HITLResponse] = {}
        self.request_handlers: Dict[str, Callable] = {}
    
    async def request_approval(self, title: str, description: str, 
                             context: Dict[str, Any] = None,
                             timeout_seconds: int = None) -> HITLResponse:
        """Request human approval for an action"""
        request = HITLRequest(
            id=str(uuid.uuid4()),
            request_type=HITLRequestType.APPROVAL,
            title=title,
            description=description,
            context=context or {},
            timeout_seconds=timeout_seconds or self.default_timeout
        )
        
        return await self._process_request(request)
    
    async def request_input(self, title: str, description: str,
                           context: Dict[str, Any] = None,
                           default_value: Any = None,
                           required: bool = True,
                           timeout_seconds: int = None) -> HITLResponse:
        """Request human input"""
        request = HITLRequest(
            id=str(uuid.uuid4()),
            request_type=HITLRequestType.INPUT,
            title=title,
            description=description,
            context=context or {},
            default_value=default_value,
            required=required,
            timeout_seconds=timeout_seconds or self.default_timeout
        )
        
        return await self._process_request(request)
    
    async def request_choice(self, title: str, description: str,
                           options: List[str],
                           context: Dict[str, Any] = None,
                           default_value: str = None,
                           timeout_seconds: int = None) -> HITLResponse:
        """Request human choice from options"""
        request = HITLRequest(
            id=str(uuid.uuid4()),
            request_type=HITLRequestType.CHOICE,
            title=title,
            description=description,
            options=options,
            context=context or {},
            default_value=default_value,
            timeout_seconds=timeout_seconds or self.default_timeout
        )
        
        return await self._process_request(request)
    
    async def request_review(self, title: str, content: str,
                           context: Dict[str, Any] = None,
                           timeout_seconds: int = None) -> HITLResponse:
        """Request human review of content"""
        review_context = context or {}
        review_context['content'] = content
        
        request = HITLRequest(
            id=str(uuid.uuid4()),
            request_type=HITLRequestType.REVIEW,
            title=title,
            description="Please review the following content",
            context=review_context,
            timeout_seconds=timeout_seconds or self.default_timeout
        )
        
        return await self._process_request(request)
    
    async def request_confirmation(self, title: str, description: str,
                                 context: Dict[str, Any] = None,
                                 timeout_seconds: int = None) -> HITLResponse:
        """Request human confirmation"""
        request = HITLRequest(
            id=str(uuid.uuid4()),
            request_type=HITLRequestType.CONFIRMATION,
            title=title,
            description=description,
            context=context or {},
            timeout_seconds=timeout_seconds or self.default_timeout
        )
        
        return await self._process_request(request)
    
    async def request_feedback(self, title: str, description: str,
                             context: Dict[str, Any] = None,
                             timeout_seconds: int = None) -> HITLResponse:
        """Request human feedback"""
        request = HITLRequest(
            id=str(uuid.uuid4()),
            request_type=HITLRequestType.FEEDBACK,
            title=title,
            description=description,
            context=context or {},
            timeout_seconds=timeout_seconds or self.default_timeout
        )
        
        return await self._process_request(request)
    
    async def _process_request(self, request: HITLRequest) -> HITLResponse:
        """Process a HITL request"""
        logger.info(f"Processing HITL request: {request.id} ({request.request_type.value})")
        
        self.pending_requests[request.id] = request
        
        try:
            # Check if interface is available
            if not self.interface.is_available():
                logger.warning("Human interface not available, using default response")
                return self._get_default_response(request)
            
            # Present request to human with timeout
            if request.timeout_seconds:
                response = await asyncio.wait_for(
                    self.interface.present_request(request),
                    timeout=request.timeout_seconds
                )
            else:
                response = await self.interface.present_request(request)
            
            # Calculate response time
            if response.responded_at and request.created_at:
                response.response_time = response.responded_at - request.created_at
            
            self.completed_requests[request.id] = response
            
            if request.id in self.pending_requests:
                del self.pending_requests[request.id]
            
            logger.info(f"HITL request completed: {request.id} -> {response.status.value}")
            return response
            
        except asyncio.TimeoutError:
            logger.warning(f"HITL request timed out: {request.id}")
            timeout_response = HITLResponse(
                request_id=request.id,
                status=HITLStatus.TIMEOUT,
                value=request.default_value
            )
            
            self.completed_requests[request.id] = timeout_response
            
            if request.id in self.pending_requests:
                del self.pending_requests[request.id]
            
            return timeout_response
        
        except Exception as e:
            logger.error(f"HITL request failed: {request.id} - {str(e)}")
            error_response = HITLResponse(
                request_id=request.id,
                status=HITLStatus.REJECTED,
                feedback=f"Error: {str(e)}"
            )
            
            self.completed_requests[request.id] = error_response
            
            if request.id in self.pending_requests:
                del self.pending_requests[request.id]
            
            return error_response
    
    def _get_default_response(self, request: HITLRequest) -> HITLResponse:
        """Get default response when human is not available"""
        if request.default_value is not None:
            return HITLResponse(
                request_id=request.id,
                status=HITLStatus.COMPLETED,
                value=request.default_value,
                feedback="Used default value (human not available)"
            )
        elif request.required:
            return HITLResponse(
                request_id=request.id,
                status=HITLStatus.REJECTED,
                feedback="Human input required but not available"
            )
        else:
            return HITLResponse(
                request_id=request.id,
                status=HITLStatus.COMPLETED,
                value=None,
                feedback="Skipped (human not available, not required)"
            )
    
    def get_request_status(self, request_id: str) -> Optional[HITLStatus]:
        """Get status of a request"""
        if request_id in self.pending_requests:
            return HITLStatus.PENDING
        elif request_id in self.completed_requests:
            return self.completed_requests[request_id].status
        else:
            return None
    
    def get_pending_requests(self) -> List[HITLRequest]:
        """Get all pending requests"""
        return list(self.pending_requests.values())
    
    def get_completed_requests(self) -> List[HITLResponse]:
        """Get all completed requests"""
        return list(self.completed_requests.values())
    
    def cancel_request(self, request_id: str) -> bool:
        """Cancel a pending request"""
        if request_id in self.pending_requests:
            request = self.pending_requests[request_id]
            del self.pending_requests[request_id]
            
            cancelled_response = HITLResponse(
                request_id=request_id,
                status=HITLStatus.CANCELLED,
                feedback="Cancelled by system"
            )
            self.completed_requests[request_id] = cancelled_response
            
            logger.info(f"HITL request cancelled: {request_id}")
            return True
        
        return False

# Global HITL manager instance
hitl_manager = HITLManager()
