Cagent Documentation
====================

Welcome to the Cagent documentation! Cagent is a comprehensive AI Agent Workflow Library with Human-in-the-Loop (HITL) support, designed to help you build sophisticated AI-powered automation systems.

.. toctree::
   :maxdepth: 2
   :caption: Getting Started

   installation
   quickstart
   configuration

.. toctree::
   :maxdepth: 2
   :caption: Core Concepts

   concepts/workflows
   concepts/agents
   concepts/hitl
   concepts/tools

.. toctree::
   :maxdepth: 2
   :caption: API Reference

   api/core
   api/agents
   api/workflows
   api/interfaces
   api/integrations

.. toctree::
   :maxdepth: 2
   :caption: Guides

   guides/basic-workflow
   guides/hitl-integration
   guides/web-interface
   guides/custom-agents
   guides/tool-development

.. toctree::
   :maxdepth: 2
   :caption: Examples

   examples/basic-usage
   examples/advanced-workflows
   examples/hitl-scenarios
   examples/web-integration

.. toctree::
   :maxdepth: 2
   :caption: Development

   development/contributing
   development/testing
   development/deployment
   development/troubleshooting

.. toctree::
   :maxdepth: 2
   :caption: Reference

   reference/cli
   reference/configuration
   reference/errors
   reference/changelog

What is Cagent?
---------------

Cagent is a powerful Python library that enables you to:

* **Build AI Agent Workflows**: Create complex, multi-step AI workflows with intelligent planning and execution
* **Human-in-the-Loop Integration**: Incorporate human oversight, approval, and feedback into automated processes
* **Tool Calling**: Enable AI agents to use external tools and APIs for enhanced capabilities
* **MCP Integration**: Connect to Model Context Protocol (MCP) servers for additional functionality
* **Web Interfaces**: Provide modern web-based interfaces for human interaction
* **Scalable Architecture**: Built on Celery for distributed task execution and Redis for caching

Key Features
------------

* 🤖 **Multi-Provider AI Support**: OpenAI, Anthropic, OpenRouter, and more
* 🔧 **Tool Calling**: Extensible tool system with built-in and custom tools
* 👥 **Human-in-the-Loop**: Console and web-based interfaces for human interaction
* 📊 **Workflow Management**: Intelligent planning, execution, and monitoring
* 🌐 **Web Interface**: Modern, responsive web UI for HITL interactions
* ⚡ **Async Support**: Full async/await support for high-performance applications
* 🔧 **CLI Tools**: Comprehensive command-line interface for system management
* 📈 **Monitoring**: Built-in logging, metrics, and health checks
* 🧪 **Testing**: Comprehensive test suite with mocking and coverage

Quick Example
-------------

Here's a simple example of creating and running a workflow with HITL support:

.. code-block:: python

   from cagent import Orchestrator, HITLManager

   # Initialize orchestrator with HITL enabled
   orchestrator = Orchestrator(enable_hitl=True)

   # Submit a tool-enabled workflow
   workflow_config = {
       "workflow_id": "research_workflow",
       "tasks": [
           {
               "agent_name": "ResearchAgent",
               "task_description": "Research AI trends in 2024",
               "tools": ["web_search", "calculator"],
               "provider": "openai",
               "model": "gpt-4"
           }
       ]
   }

   # This will prompt for human approval before execution
   task_id = orchestrator.submit_tool_workflow(workflow_config)

Installation
------------

Install Cagent using pip:

.. code-block:: bash

   pip install cagent

For development with all optional dependencies:

.. code-block:: bash

   pip install cagent[all]

Getting Started
---------------

1. **Initialize the system**: ``cagent system init``
2. **Create a workflow**: ``cagent workflow create``
3. **Run an agent**: ``cagent agent run``
4. **Start web interface**: ``cagent hitl web``

For more detailed information, see the :doc:`quickstart` guide.

Support
-------

* 📖 **Documentation**: https://cagent.readthedocs.io/
* 🐛 **Issues**: https://github.com/cagent/cagent/issues
* 💬 **Discussions**: https://github.com/cagent/cagent/discussions
* 📧 **Email**: team@cagent.ai

License
-------

Cagent is licensed under the MIT License. See the LICENSE file for details.

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
