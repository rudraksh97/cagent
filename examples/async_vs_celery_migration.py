"""
Example demonstrating the migration from Celery to async execution
and how to use the hybrid orchestrator.
"""

import asyncio
import logging
from cagent.core.hybrid_orchestrator import get_hybrid_orchestrator, TaskExecutionMode

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def example_simple_ai_task():
    """Example of a simple AI task that would use async execution"""
    orchestrator = get_hybrid_orchestrator()
    
    # This will automatically choose async execution for simple tasks
    task_id = await orchestrator.submit_ai_task(
        agent_name="simple_agent",
        task="Generate a short summary of Python async programming",
        context={"max_length": 200},
        execution_mode=TaskExecutionMode.AUTO  # Let it choose automatically
    )
    
    logger.info(f"Submitted simple AI task: {task_id}")
    
    # Wait for completion
    result = await orchestrator.wait_for_task(task_id, timeout=60)
    logger.info(f"Simple AI task result: {result}")
    
    return result

async def example_tool_enabled_task():
    """Example of a tool-enabled task"""
    orchestrator = get_hybrid_orchestrator()
    
    # This will use async execution for simple tool tasks
    task_id = await orchestrator.submit_tool_enabled_task(
        agent_name="research_agent",
        task_description="Research the latest Python async features and create a summary",
        context={"topic": "Python async/await"},
        tools=["web_search", "summarize"],
        max_iterations=3,  # Simple task with few iterations
        execution_mode=TaskExecutionMode.ASYNC  # Force async execution
    )
    
    logger.info(f"Submitted tool-enabled task: {task_id}")
    
    # Wait for completion
    result = await orchestrator.wait_for_task(task_id, timeout=120)
    logger.info(f"Tool-enabled task result: {result}")
    
    return result

async def example_mcp_task():
    """Example of an MCP task (prefer async)"""
    orchestrator = get_hybrid_orchestrator()
    
    # MCP tasks are typically simple and use async
    task_id = await orchestrator.submit_mcp_task(
        server_name="filesystem",
        tool_name="read_file",
        arguments={"path": "/path/to/file.txt"},
        execution_mode=TaskExecutionMode.ASYNC
    )
    
    logger.info(f"Submitted MCP task: {task_id}")
    
    result = await orchestrator.wait_for_task(task_id, timeout=30)
    logger.info(f"MCP task result: {result}")
    
    return result

async def example_complex_workflow():
    """Example of a complex workflow that should use Celery"""
    orchestrator = get_hybrid_orchestrator()
    
    # Complex workflows always use Celery
    workflow_config = {
        "name": "complex_data_processing",
        "phases": [
            {
                "phase_description": "Data collection and validation",
                "tasks": [
                    {
                        "agent_name": "data_collector",
                        "task_description": "Collect data from multiple sources",
                        "tools": ["api_call", "data_validation"],
                        "max_iterations": 10
                    }
                ]
            },
            {
                "phase_description": "Data processing and analysis",
                "tasks": [
                    {
                        "agent_name": "data_processor",
                        "task_description": "Process and analyze collected data",
                        "tools": ["data_transform", "statistical_analysis"],
                        "max_iterations": 15
                    }
                ]
            }
        ]
    }
    
    task_id = orchestrator.submit_orchestration_task(workflow_config)
    logger.info(f"Submitted complex workflow: {task_id}")
    
    # For Celery tasks, you'd typically poll for results
    result = orchestrator.get_task_result(task_id)
    logger.info(f"Complex workflow result: {result}")
    
    return result

async def example_performance_comparison():
    """Compare performance between async and Celery for simple tasks"""
    orchestrator = get_hybrid_orchestrator()
    
    # Test async execution
    start_time = asyncio.get_event_loop().time()
    
    async_tasks = []
    for i in range(5):
        task_id = await orchestrator.submit_ai_task(
            agent_name=f"test_agent_{i}",
            task=f"Generate a simple response {i}",
            execution_mode=TaskExecutionMode.ASYNC
        )
        async_tasks.append(task_id)
    
    # Wait for all async tasks
    async_results = []
    for task_id in async_tasks:
        result = await orchestrator.wait_for_task(task_id, timeout=30)
        async_results.append(result)
    
    async_duration = asyncio.get_event_loop().time() - start_time
    logger.info(f"Async execution completed in {async_duration:.2f} seconds")
    
    # Test Celery execution
    start_time = asyncio.get_event_loop().time()
    
    celery_tasks = []
    for i in range(5):
        task_id = await orchestrator.submit_ai_task(
            agent_name=f"test_agent_{i}",
            task=f"Generate a simple response {i}",
            execution_mode=TaskExecutionMode.CELERY
        )
        celery_tasks.append(task_id)
    
    # Wait for all Celery tasks
    celery_results = []
    for task_id in celery_tasks:
        result = orchestrator.wait_for_task(task_id, timeout=60)
        celery_results.append(result)
    
    celery_duration = asyncio.get_event_loop().time() - start_time
    logger.info(f"Celery execution completed in {celery_duration:.2f} seconds")
    
    logger.info(f"Performance comparison:")
    logger.info(f"  Async: {async_duration:.2f}s")
    logger.info(f"  Celery: {celery_duration:.2f}s")
    logger.info(f"  Speedup: {celery_duration/async_duration:.2f}x")

async def example_system_monitoring():
    """Monitor system stats for both async and Celery executors"""
    orchestrator = get_hybrid_orchestrator()
    
    stats = orchestrator.get_system_stats()
    logger.info("System Statistics:")
    logger.info(f"  Async Executor:")
    logger.info(f"    Active tasks: {stats['async_executor']['active_tasks']}")
    logger.info(f"    Completed tasks: {stats['async_executor']['completed_tasks']}")
    logger.info(f"    Available slots: {stats['async_executor']['available_slots']}")
    logger.info(f"  Celery Orchestrator:")
    logger.info(f"    Active workflows: {stats['celery_orchestrator']['active_workflows']}")
    logger.info(f"  Execution mode: {stats['execution_mode']}")

async def main():
    """Main example function"""
    logger.info("Starting async vs Celery migration examples")
    
    try:
        # Example 1: Simple AI task (uses async)
        await example_simple_ai_task()
        
        # Example 2: Tool-enabled task (uses async)
        await example_tool_enabled_task()
        
        # Example 3: MCP task (uses async)
        await example_mcp_task()
        
        # Example 4: Complex workflow (uses Celery)
        # await example_complex_workflow()  # Commented out as it requires Celery setup
        
        # Example 5: Performance comparison
        # await example_performance_comparison()  # Commented out as it requires both setups
        
        # Example 6: System monitoring
        await example_system_monitoring()
        
    except Exception as e:
        logger.error(f"Example failed: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(main())

