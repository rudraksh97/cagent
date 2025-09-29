"""
Web-based Human-in-the-Loop (HITL) interface
Provides a modern web UI for human interaction with AI workflows
"""

import asyncio
import json
import logging
import time
from typing import Dict, Any, List, Optional
from dataclasses import asdict
from flask import Flask, render_template, request, jsonify, session
from flask_socketio import SocketIO, emit, join_room, leave_room
import threading
from .hitl import HITLManager, HITLRequest, HITLResponse, HITLRequestType, HITLStatus

logger = logging.getLogger(__name__)

class WebHITLInterface:
    """Web-based human interaction interface using Flask and SocketIO"""
    
    def __init__(self, host: str = "0.0.0.0", port: int = 5000, debug: bool = False):
        self.host = host
        self.port = port
        self.debug = debug
        
        # Initialize Flask app
        self.app = Flask(__name__)
        self.app.secret_key = 'hitl_secret_key_change_in_production'
        
        # Initialize SocketIO
        self.socketio = SocketIO(self.app, cors_allowed_origins="*")
        
        # Store pending requests and responses
        self.pending_requests: Dict[str, HITLRequest] = {}
        self.responses: Dict[str, HITLResponse] = {}
        self.request_events: Dict[str, asyncio.Event] = {}
        
        # Setup routes
        self._setup_routes()
        self._setup_socketio_events()
        
        # Start web server in background thread
        self.server_thread = None
        self.server_running = False
    
    def _setup_routes(self):
        """Setup Flask routes"""
        
        @self.app.route('/')
        def index():
            return render_template('hitl_dashboard.html')
        
        @self.app.route('/api/requests')
        def get_requests():
            """Get all pending requests"""
            return jsonify({
                'pending': [asdict(req) for req in self.pending_requests.values()],
                'completed': [asdict(resp) for resp in self.responses.values()]
            })
        
        @self.app.route('/api/requests/<request_id>')
        def get_request(request_id):
            """Get specific request"""
            if request_id in self.pending_requests:
                return jsonify(asdict(self.pending_requests[request_id]))
            elif request_id in self.responses:
                return jsonify(asdict(self.responses[request_id]))
            else:
                return jsonify({'error': 'Request not found'}), 404
        
        @self.app.route('/api/requests/<request_id>/respond', methods=['POST'])
        def respond_to_request(request_id):
            """Submit response to a request"""
            if request_id not in self.pending_requests:
                return jsonify({'error': 'Request not found'}), 404
            
            data = request.get_json()
            status = data.get('status')
            value = data.get('value')
            feedback = data.get('feedback', '')
            
            try:
                hitl_status = HITLStatus(status)
            except ValueError:
                return jsonify({'error': 'Invalid status'}), 400
            
            # Create response
            response = HITLResponse(
                request_id=request_id,
                status=hitl_status,
                value=value,
                feedback=feedback
            )
            
            # Store response
            self.responses[request_id] = response
            
            # Remove from pending
            del self.pending_requests[request_id]
            
            # Notify waiting coroutine
            if request_id in self.request_events:
                self.request_events[request_id].set()
            
            # Emit to connected clients
            self.socketio.emit('request_completed', {
                'request_id': request_id,
                'response': asdict(response)
            })
            
            return jsonify({'success': True, 'response': asdict(response)})
        
        @self.app.route('/api/status')
        def get_status():
            """Get HITL system status"""
            return jsonify({
                'pending_requests': len(self.pending_requests),
                'completed_requests': len(self.responses),
                'server_running': self.server_running
            })
    
    def _setup_socketio_events(self):
        """Setup SocketIO events"""
        
        @self.socketio.on('connect')
        def handle_connect():
            logger.info(f"Client connected: {request.sid}")
            emit('status', {'message': 'Connected to HITL interface'})
        
        @self.socketio.on('disconnect')
        def handle_disconnect():
            logger.info(f"Client disconnected: {request.sid}")
        
        @self.socketio.on('join_room')
        def handle_join_room(data):
            room = data.get('room', 'default')
            join_room(room)
            emit('status', {'message': f'Joined room: {room}'})
        
        @self.socketio.on('leave_room')
        def handle_leave_room(data):
            room = data.get('room', 'default')
            leave_room(room)
            emit('status', {'message': f'Left room: {room}'})
    
    async def present_request(self, request: HITLRequest) -> HITLResponse:
        """Present a request to the human via web interface"""
        logger.info(f"Presenting request {request.id} via web interface")
        
        # Store request
        self.pending_requests[request.id] = request
        
        # Create event for waiting
        event = asyncio.Event()
        self.request_events[request.id] = event
        
        # Emit to all connected clients
        self.socketio.emit('new_request', {
            'request': asdict(request)
        })
        
        # Wait for response with timeout
        try:
            if request.timeout_seconds:
                await asyncio.wait_for(event.wait(), timeout=request.timeout_seconds)
            else:
                await event.wait()
        except asyncio.TimeoutError:
            logger.warning(f"Request {request.id} timed out")
            # Create timeout response
            timeout_response = HITLResponse(
                request_id=request.id,
                status=HITLStatus.TIMEOUT,
                value=request.default_value
            )
            self.responses[request.id] = timeout_response
            if request.id in self.pending_requests:
                del self.pending_requests[request.id]
            return timeout_response
        
        # Get response
        if request.id in self.responses:
            response = self.responses[request.id]
            # Clean up
            if request.id in self.request_events:
                del self.request_events[request.id]
            return response
        else:
            # Fallback response
            return HITLResponse(
                request_id=request.id,
                status=HITLStatus.REJECTED,
                feedback="No response received"
            )
    
    def is_available(self) -> bool:
        """Check if web interface is available"""
        return self.server_running
    
    def start_server(self):
        """Start the web server in a background thread"""
        if self.server_thread and self.server_thread.is_alive():
            logger.warning("Web server is already running")
            return
        
        def run_server():
            try:
                self.server_running = True
                logger.info(f"Starting HITL web interface on {self.host}:{self.port}")
                self.socketio.run(
                    self.app,
                    host=self.host,
                    port=self.port,
                    debug=self.debug,
                    use_reloader=False
                )
            except Exception as e:
                logger.error(f"Web server failed: {str(e)}")
            finally:
                self.server_running = False
        
        self.server_thread = threading.Thread(target=run_server, daemon=True)
        self.server_thread.start()
        
        # Wait a moment for server to start
        time.sleep(1)
    
    def stop_server(self):
        """Stop the web server"""
        if self.server_thread and self.server_thread.is_alive():
            logger.info("Stopping HITL web interface")
            # Note: Flask-SocketIO doesn't have a clean shutdown method
            # In production, you'd want to implement proper shutdown
            self.server_running = False

class WebHITLManager(HITLManager):
    """HITL Manager with web interface"""
    
    def __init__(self, host: str = "0.0.0.0", port: int = 5000, debug: bool = False):
        self.web_interface = WebHITLInterface(host, port, debug)
        super().__init__(interface=self.web_interface)
        
        # Start web server
        self.web_interface.start_server()
        
        logger.info(f"Web HITL Manager initialized on {host}:{port}")
    
    def get_web_url(self) -> str:
        """Get the web interface URL"""
        return f"http://{self.web_interface.host}:{self.web_interface.port}"
    
    def stop(self):
        """Stop the web interface"""
        self.web_interface.stop_server()

# Create templates directory and HTML template
import os

def create_web_templates():
    """Create web templates for HITL interface"""
    templates_dir = os.path.join(os.path.dirname(__file__), 'templates')
    os.makedirs(templates_dir, exist_ok=True)
    
    # Create the main dashboard template
    dashboard_html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Human-in-the-Loop Dashboard</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.0.1/socket.io.js"></script>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
        }
        .header {
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            margin-bottom: 20px;
        }
        .status {
            display: inline-block;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 12px;
            font-weight: bold;
        }
        .status.connected { background: #d4edda; color: #155724; }
        .status.disconnected { background: #f8d7da; color: #721c24; }
        .request-card {
            background: white;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 20px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .request-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 15px;
        }
        .request-title {
            font-size: 18px;
            font-weight: bold;
            color: #333;
        }
        .request-type {
            background: #007bff;
            color: white;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 12px;
        }
        .request-description {
            color: #666;
            margin-bottom: 15px;
            line-height: 1.5;
        }
        .context-section {
            background: #f8f9fa;
            padding: 15px;
            border-radius: 4px;
            margin-bottom: 15px;
        }
        .context-title {
            font-weight: bold;
            margin-bottom: 10px;
            color: #495057;
        }
        .context-item {
            margin-bottom: 8px;
        }
        .context-key {
            font-weight: bold;
            color: #495057;
        }
        .response-section {
            border-top: 1px solid #dee2e6;
            padding-top: 15px;
        }
        .response-buttons {
            display: flex;
            gap: 10px;
            margin-bottom: 15px;
        }
        .btn {
            padding: 10px 20px;
            border: none;
            border-radius: 4px;
            cursor: pointer;
            font-size: 14px;
            font-weight: bold;
        }
        .btn-approve {
            background: #28a745;
            color: white;
        }
        .btn-reject {
            background: #dc3545;
            color: white;
        }
        .btn-feedback {
            background: #17a2b8;
            color: white;
        }
        .btn:hover {
            opacity: 0.8;
        }
        .input-section {
            margin-bottom: 15px;
        }
        .input-section label {
            display: block;
            margin-bottom: 5px;
            font-weight: bold;
            color: #495057;
        }
        .input-section input,
        .input-section textarea,
        .input-section select {
            width: 100%;
            padding: 8px;
            border: 1px solid #ced4da;
            border-radius: 4px;
            font-size: 14px;
        }
        .input-section textarea {
            height: 100px;
            resize: vertical;
        }
        .options-list {
            list-style: none;
            padding: 0;
        }
        .options-list li {
            padding: 8px;
            border: 1px solid #dee2e6;
            margin-bottom: 5px;
            border-radius: 4px;
            cursor: pointer;
        }
        .options-list li:hover {
            background: #f8f9fa;
        }
        .options-list li.selected {
            background: #007bff;
            color: white;
        }
        .empty-state {
            text-align: center;
            color: #6c757d;
            padding: 40px;
        }
        .loading {
            text-align: center;
            color: #6c757d;
            padding: 20px;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Human-in-the-Loop Dashboard</h1>
            <div>
                <span id="connection-status" class="status disconnected">Disconnected</span>
                <span id="request-count">0 pending requests</span>
            </div>
        </div>
        
        <div id="requests-container">
            <div class="empty-state">
                <h3>No pending requests</h3>
                <p>Waiting for AI workflows to request human input...</p>
            </div>
        </div>
    </div>

    <script>
        const socket = io();
        const requestsContainer = document.getElementById('requests-container');
        const connectionStatus = document.getElementById('connection-status');
        const requestCount = document.getElementById('request-count');
        
        let pendingRequests = {};
        
        socket.on('connect', function() {
            connectionStatus.textContent = 'Connected';
            connectionStatus.className = 'status connected';
            console.log('Connected to HITL interface');
        });
        
        socket.on('disconnect', function() {
            connectionStatus.textContent = 'Disconnected';
            connectionStatus.className = 'status disconnected';
            console.log('Disconnected from HITL interface');
        });
        
        socket.on('new_request', function(data) {
            console.log('New request received:', data);
            addRequest(data.request);
        });
        
        socket.on('request_completed', function(data) {
            console.log('Request completed:', data);
            removeRequest(data.request_id);
        });
        
        function addRequest(request) {
            pendingRequests[request.id] = request;
            updateRequestCount();
            renderRequests();
        }
        
        function removeRequest(requestId) {
            delete pendingRequests[requestId];
            updateRequestCount();
            renderRequests();
        }
        
        function updateRequestCount() {
            const count = Object.keys(pendingRequests).length;
            requestCount.textContent = `${count} pending request${count !== 1 ? 's' : ''}`;
        }
        
        function renderRequests() {
            const requests = Object.values(pendingRequests);
            
            if (requests.length === 0) {
                requestsContainer.innerHTML = `
                    <div class="empty-state">
                        <h3>No pending requests</h3>
                        <p>Waiting for AI workflows to request human input...</p>
                    </div>
                `;
                return;
            }
            
            requestsContainer.innerHTML = requests.map(request => `
                <div class="request-card" id="request-${request.id}">
                    <div class="request-header">
                        <div class="request-title">${request.title}</div>
                        <div class="request-type">${request.request_type}</div>
                    </div>
                    <div class="request-description">${request.description}</div>
                    
                    ${renderContext(request.context)}
                    ${renderResponseSection(request)}
                </div>
            `).join('');
        }
        
        function renderContext(context) {
            if (!context || Object.keys(context).length === 0) {
                return '';
            }
            
            return `
                <div class="context-section">
                    <div class="context-title">Context</div>
                    ${Object.entries(context).map(([key, value]) => `
                        <div class="context-item">
                            <span class="context-key">${key}:</span> ${JSON.stringify(value)}
                        </div>
                    `).join('')}
                </div>
            `;
        }
        
        function renderResponseSection(request) {
            const requestType = request.request_type;
            
            if (requestType === 'approval') {
                return renderApprovalResponse(request);
            } else if (requestType === 'input') {
                return renderInputResponse(request);
            } else if (requestType === 'choice') {
                return renderChoiceResponse(request);
            } else if (requestType === 'review') {
                return renderReviewResponse(request);
            } else if (requestType === 'confirmation') {
                return renderConfirmationResponse(request);
            } else if (requestType === 'feedback') {
                return renderFeedbackResponse(request);
            }
            
            return '';
        }
        
        function renderApprovalResponse(request) {
            return `
                <div class="response-section">
                    <div class="response-buttons">
                        <button class="btn btn-approve" onclick="respondToRequest('${request.id}', 'approved', true)">
                            Approve
                        </button>
                        <button class="btn btn-reject" onclick="respondToRequest('${request.id}', 'rejected', false)">
                            Reject
                        </button>
                    </div>
                    <div class="input-section">
                        <label for="feedback-${request.id}">Optional Feedback:</label>
                        <textarea id="feedback-${request.id}" placeholder="Enter feedback (optional)"></textarea>
                    </div>
                </div>
            `;
        }
        
        function renderInputResponse(request) {
            return `
                <div class="response-section">
                    <div class="input-section">
                        <label for="input-${request.id}">Your Input:</label>
                        <input type="text" id="input-${request.id}" placeholder="${request.default_value || 'Enter your input'}">
                    </div>
                    <div class="response-buttons">
                        <button class="btn btn-approve" onclick="submitInput('${request.id}')">
                            Submit
                        </button>
                    </div>
                </div>
            `;
        }
        
        function renderChoiceResponse(request) {
            const options = request.options || [];
            return `
                <div class="response-section">
                    <div class="input-section">
                        <label>Select an option:</label>
                        <ul class="options-list" id="options-${request.id}">
                            ${options.map((option, index) => `
                                <li onclick="selectOption('${request.id}', ${index}, '${option}')">
                                    ${option}
                                </li>
                            `).join('')}
                        </ul>
                    </div>
                    <div class="response-buttons">
                        <button class="btn btn-approve" onclick="submitChoice('${request.id}')">
                            Submit Choice
                        </button>
                    </div>
                </div>
            `;
        }
        
        function renderReviewResponse(request) {
            return `
                <div class="response-section">
                    <div class="response-buttons">
                        <button class="btn btn-approve" onclick="respondToRequest('${request.id}', 'approved', true)">
                            Approve
                        </button>
                        <button class="btn btn-reject" onclick="respondToRequest('${request.id}', 'rejected', false)">
                            Reject
                        </button>
                        <button class="btn btn-feedback" onclick="respondToRequest('${request.id}', 'completed', null)">
                            Provide Feedback
                        </button>
                    </div>
                    <div class="input-section">
                        <label for="feedback-${request.id}">Feedback:</label>
                        <textarea id="feedback-${request.id}" placeholder="Enter your feedback"></textarea>
                    </div>
                </div>
            `;
        }
        
        function renderConfirmationResponse(request) {
            return `
                <div class="response-section">
                    <div class="response-buttons">
                        <button class="btn btn-approve" onclick="respondToRequest('${request.id}', 'approved', true)">
                            Confirm
                        </button>
                        <button class="btn btn-reject" onclick="respondToRequest('${request.id}', 'rejected', false)">
                            Cancel
                        </button>
                    </div>
                </div>
            `;
        }
        
        function renderFeedbackResponse(request) {
            return `
                <div class="response-section">
                    <div class="input-section">
                        <label for="feedback-${request.id}">Your Feedback:</label>
                        <textarea id="feedback-${request.id}" placeholder="Enter your feedback"></textarea>
                    </div>
                    <div class="response-buttons">
                        <button class="btn btn-approve" onclick="submitFeedback('${request.id}')">
                            Submit Feedback
                        </button>
                    </div>
                </div>
            `;
        }
        
        function respondToRequest(requestId, status, value) {
            const feedback = document.getElementById(`feedback-${requestId}`)?.value || '';
            
            fetch(`/api/requests/${requestId}/respond`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    status: status,
                    value: value,
                    feedback: feedback
                })
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    console.log('Response submitted successfully');
                } else {
                    console.error('Failed to submit response:', data.error);
                }
            })
            .catch(error => {
                console.error('Error submitting response:', error);
            });
        }
        
        function submitInput(requestId) {
            const input = document.getElementById(`input-${requestId}`).value;
            if (!input && !pendingRequests[requestId].default_value) {
                alert('Please enter input or use default value');
                return;
            }
            
            respondToRequest(requestId, 'completed', input || pendingRequests[requestId].default_value);
        }
        
        function selectOption(requestId, index, option) {
            // Remove previous selection
            document.querySelectorAll(`#options-${requestId} li`).forEach(li => {
                li.classList.remove('selected');
            });
            
            // Add selection to clicked option
            document.querySelector(`#options-${requestId} li:nth-child(${index + 1})`).classList.add('selected');
            
            // Store selection
            window.selectedOption = option;
        }
        
        function submitChoice(requestId) {
            if (!window.selectedOption) {
                alert('Please select an option');
                return;
            }
            
            respondToRequest(requestId, 'completed', window.selectedOption);
        }
        
        function submitFeedback(requestId) {
            const feedback = document.getElementById(`feedback-${requestId}`).value;
            if (!feedback) {
                alert('Please enter feedback');
                return;
            }
            
            respondToRequest(requestId, 'completed', feedback);
        }
        
        // Load initial requests
        fetch('/api/requests')
            .then(response => response.json())
            .then(data => {
                data.pending.forEach(request => addRequest(request));
            })
            .catch(error => {
                console.error('Error loading requests:', error);
            });
    </script>
</body>
</html>
    """
    
    with open(os.path.join(templates_dir, 'hitl_dashboard.html'), 'w') as f:
        f.write(dashboard_html)
    
    logger.info("Web templates created successfully")

# Initialize web templates when module is imported
create_web_templates()

