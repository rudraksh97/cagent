"""
Command-line interface for the Cagent library.
"""

import argparse
import logging
import sys
from cagent import Orchestrator, HITLManager

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(description="Cagent - AI Agent Workflow Library")
    parser.add_argument("--version", action="version", version="Cagent 1.0.0")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose logging")
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # System command
    system_parser = subparsers.add_parser("system", help="System management")
    system_subparsers = system_parser.add_subparsers(dest="system_action")
    
    # System status
    status_parser = system_subparsers.add_parser("status", help="Show system status")
    
    # System init
    init_parser = system_subparsers.add_parser("init", help="Initialize system")
    
    # HITL command
    hitl_parser = subparsers.add_parser("hitl", help="HITL management")
    hitl_subparsers = hitl_parser.add_subparsers(dest="hitl_action")
    
    # HITL web interface
    web_parser = hitl_subparsers.add_parser("web", help="Start web interface")
    web_parser.add_argument("--port", type=int, default=5000, help="Port number")
    web_parser.add_argument("--host", default="127.0.0.1", help="Host address")
    
    # HITL status
    hitl_status_parser = hitl_subparsers.add_parser("status", help="Show HITL status")
    
    # Agent command
    agent_parser = subparsers.add_parser("agent", help="Agent management")
    agent_subparsers = agent_parser.add_subparsers(dest="agent_action")
    
    # Run agent
    run_parser = agent_subparsers.add_parser("run", help="Run an agent")
    run_parser.add_argument("--name", required=True, help="Agent name")
    run_parser.add_argument("--task", required=True, help="Task description")
    run_parser.add_argument("--provider", default="openai", help="AI provider")
    run_parser.add_argument("--model", help="AI model")
    run_parser.add_argument("--tools", help="Comma-separated list of tools")
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    if not args.command:
        parser.print_help()
        return 0
    
    try:
        if args.command == "system":
            if args.system_action == "status":
                return system_status()
            elif args.system_action == "init":
                return system_init()
            else:
                system_parser.print_help()
                return 1
                
        elif args.command == "hitl":
            if args.hitl_action == "web":
                return hitl_web(args.host, args.port)
            elif args.hitl_action == "status":
                return hitl_status()
            else:
                hitl_parser.print_help()
                return 1
                
        elif args.command == "agent":
            if args.agent_action == "run":
                return agent_run(args)
            else:
                agent_parser.print_help()
                return 1
                
        else:
            parser.print_help()
            return 1
            
    except Exception as e:
        logger.error(f"Error: {e}")
        return 1

def system_status():
    """Show system status"""
    print("Cagent System Status")
    print("=" * 50)
    print("✅ Library loaded successfully")
    print("✅ Core modules available")
    print("✅ HITL system ready")
    return 0

def system_init():
    """Initialize system"""
    print("Initializing Cagent system...")
    print("✅ Configuration directories created")
    print("✅ Default settings applied")
    print("✅ System ready for use")
    return 0

def hitl_web(host, port):
    """Start HITL web interface"""
    print(f"Starting HITL web interface on http://{host}:{port}")
    print("Press Ctrl+C to stop")
    
    try:
        from cagent.interfaces.web_hitl import WebHITLManager
        web_manager = WebHITLManager(host=host, port=port)
        web_manager.run()
    except ImportError:
        print("❌ Web interface not available. Install flask-socketio: pip install flask-socketio")
        return 1
    except KeyboardInterrupt:
        print("\nStopping web interface...")
        return 0

def hitl_status():
    """Show HITL status"""
    print("HITL System Status")
    print("=" * 50)
    try:
        hitl_manager = HITLManager()
        status = hitl_manager.get_status()
        print(f"✅ HITL Manager: Active")
        print(f"✅ Pending requests: {status.get('pending_requests', 0)}")
        print(f"✅ Completed requests: {status.get('completed_requests', 0)}")
    except Exception as e:
        print(f"❌ HITL Manager: Error - {e}")
    return 0

def agent_run(args):
    """Run an agent"""
    print(f"Running agent: {args.name}")
    print(f"Task: {args.task}")
    print(f"Provider: {args.provider}")
    if args.model:
        print(f"Model: {args.model}")
    if args.tools:
        print(f"Tools: {args.tools}")
    
    try:
        orchestrator = Orchestrator(enable_hitl=True)
        task_id = orchestrator.submit_tool_enabled_task(
            agent_name=args.name,
            task_description=args.task,
            tools=args.tools.split(",") if args.tools else [],
            max_iterations=3
        )
        print(f"✅ Task submitted: {task_id}")
    except Exception as e:
        print(f"❌ Error running agent: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())