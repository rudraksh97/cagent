# Async vs Celery Migration Guide

## Overview

This guide helps you understand when to use async execution vs Celery for your AI agent tasks in the Cagent framework.

## Current Celery Usage

Your project currently uses Celery for:
- AI task execution (`submit_ai_task`)
- Tool-enabled tasks (`submit_tool_enabled_task`)
- MCP server interactions (`submit_mcp_task`)
- Complex workflow orchestration
- Data processing tasks

## When to Use Async vs Celery

### ✅ Use Async For:

**Simple AI Tasks**
- Short prompts (< 1000 characters)
- Single-step completions
- Tasks that complete in < 5 minutes
- No complex retry logic needed

**Tool-Enabled Tasks**
- Few tools (< 5 tools)
- Low iteration count (< 5 iterations)
- Simple tool interactions
- Fast execution expected

**MCP Tasks**
- Simple server interactions
- File operations
- API calls
- Database queries

**Real-time Tasks**
- Interactive responses
- Live chat/completion
- Immediate feedback needed

### ❌ Keep Celery For:

**Complex Workflows**
- Multi-phase orchestration
- Long-running processes (> 5 minutes)
- Tasks requiring persistence across restarts
- Complex retry logic with exponential backoff

**Distributed Processing**
- Multiple worker machines
- Load balancing across workers
- Task routing to specific workers
- Horizontal scaling

**Production Workflows**
- Critical business processes
- Tasks requiring monitoring/alerting
- Audit trails and compliance
- Scheduled/recurring tasks

## Migration Strategy

### Phase 1: Hybrid Implementation
Use the `HybridOrchestrator` to automatically choose execution mode:

```python
from cagent.core.hybrid_orchestrator import get_hybrid_orchestrator

orchestrator = get_hybrid_orchestrator()

# Automatically chooses async for simple tasks
task_id = await orchestrator.submit_ai_task(
    agent_name="simple_agent",
    task="Generate a short summary",
    execution_mode="auto"  # Let it decide
)
```

### Phase 2: Force Async for Simple Tasks
Explicitly use async for tasks you know are simple:

```python
# Force async execution
task_id = await orchestrator.submit_ai_task(
    agent_name="research_agent",
    task="Find information about Python async",
    tools=["web_search"],
    max_iterations=3,
    execution_mode="async"  # Force async
)
```

### Phase 3: Keep Celery for Complex Tasks
Use Celery for workflows that need persistence and reliability:

```python
# Complex workflow always uses Celery
workflow_config = {
    "name": "data_processing_pipeline",
    "phases": [
        {
            "phase_description": "Data collection",
            "tasks": [
                {
                    "agent_name": "data_collector",
                    "task_description": "Collect from multiple APIs",
                    "tools": ["api_call", "data_validation"],
                    "max_iterations": 10
                }
            ]
        }
    ]
}

task_id = orchestrator.submit_orchestration_task(workflow_config)
```

## Performance Comparison

### Async Advantages:
- **Lower latency**: No message broker overhead
- **Simpler deployment**: No Redis/RabbitMQ required
- **Better resource usage**: No separate worker processes
- **Faster startup**: No broker connection delays

### Celery Advantages:
- **Reliability**: Tasks survive application restarts
- **Scalability**: Distribute across multiple machines
- **Monitoring**: Built-in task tracking and metrics
- **Retry logic**: Sophisticated retry mechanisms

## Configuration

### Async Executor Settings

```python
from cagent.core.async_orchestrator import get_async_executor

executor = get_async_executor()
executor.max_concurrent_tasks = 20  # Adjust concurrency
```

### Hybrid Orchestrator Settings

```python
from cagent.core.hybrid_orchestrator import get_hybrid_orchestrator

orchestrator = get_hybrid_orchestrator(
    default_mode="auto",  # auto, async, celery
    enable_persistence=True,
    enable_hitl=True
)

# Configure thresholds for automatic mode selection
orchestrator.configure_async_thresholds(
    max_tool_iterations=3,
    max_expected_duration=300,  # 5 minutes
    max_context_size=10000
)
```

## Migration Checklist

### ✅ Pre-Migration
- [ ] Identify simple vs complex tasks in your codebase
- [ ] Test async executor with sample tasks
- [ ] Set up monitoring for both execution modes
- [ ] Plan rollback strategy

### ✅ Phase 1: Hybrid Implementation
- [ ] Deploy hybrid orchestrator
- [ ] Monitor automatic mode selection
- [ ] Verify simple tasks use async
- [ ] Ensure complex tasks still use Celery

### ✅ Phase 2: Async Migration
- [ ] Migrate simple AI tasks to async
- [ ] Migrate tool-enabled tasks with few iterations
- [ ] Migrate MCP tasks to async
- [ ] Monitor performance improvements

### ✅ Phase 3: Optimization
- [ ] Fine-tune async thresholds
- [ ] Optimize concurrency settings
- [ ] Remove unnecessary Celery dependencies
- [ ] Update monitoring and alerting

## Code Examples

### Before (Celery Only)
```python
from cagent.core.orchestrator import Orchestrator

orchestrator = Orchestrator()
task_id = orchestrator.submit_ai_task(
    agent_name="agent",
    task="Simple task"
)
```

### After (Hybrid)
```python
from cagent.core.hybrid_orchestrator import get_hybrid_orchestrator

orchestrator = get_hybrid_orchestrator()
task_id = await orchestrator.submit_ai_task(
    agent_name="agent",
    task="Simple task",
    execution_mode="auto"  # Automatically chooses async
)
```

### After (Async Only)
```python
from cagent.core.async_orchestrator import get_async_executor

executor = get_async_executor()
task_id = await executor.submit_ai_task(
    agent_name="agent",
    task="Simple task"
)
```

## Monitoring and Debugging

### Async Executor Stats
```python
stats = executor.get_stats()
print(f"Active tasks: {stats['active_tasks']}")
print(f"Completed tasks: {stats['completed_tasks']}")
print(f"Available slots: {stats['available_slots']}")
```

### Hybrid Orchestrator Stats
```python
stats = orchestrator.get_system_stats()
print(f"Async executor: {stats['async_executor']}")
print(f"Celery orchestrator: {stats['celery_orchestrator']}")
```

## Troubleshooting

### Common Issues

**Task Timeout**
- Increase timeout for long-running tasks
- Consider using Celery for tasks > 5 minutes

**Memory Usage**
- Limit concurrent async tasks
- Monitor memory usage in production

**Task Failures**
- Async tasks don't persist across restarts
- Use Celery for critical tasks requiring reliability

**Performance Issues**
- Tune concurrency settings
- Monitor both async and Celery performance

## Recommendations

### For Development
- Use async for rapid prototyping
- Use hybrid orchestrator for flexibility
- Monitor performance with both modes

### For Production
- Use Celery for critical workflows
- Use async for simple, fast tasks
- Implement proper monitoring and alerting
- Have rollback plans ready

### For Scaling
- Start with async for simple tasks
- Use Celery when you need distributed processing
- Monitor resource usage and adjust accordingly
- Consider task complexity when choosing execution mode

## Conclusion

The hybrid approach gives you the best of both worlds:
- **Async** for simple, fast tasks with low latency
- **Celery** for complex, reliable workflows requiring persistence

Start with the hybrid orchestrator and gradually migrate simple tasks to async while keeping complex workflows in Celery for reliability and scalability.

