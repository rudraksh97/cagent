"""
AI Client abstraction layer supporting multiple providers:
- OpenAI
- Anthropic Claude
- OpenRouter (for open models)
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional, Union
from enum import Enum
from dataclasses import dataclass
import httpx

logger = logging.getLogger(__name__)

class AIProvider(Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OPENROUTER = "openrouter"

@dataclass
class AIMessage:
    role: str
    content: str

@dataclass
class AIResponse:
    content: str
    provider: str
    model: str
    tokens_used: Optional[int] = None
    success: bool = True
    error: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    finish_reason: Optional[str] = None

class AIClientFactory:
    """Factory for creating AI clients based on provider"""
    
    @staticmethod
    def create_client(provider: AIProvider, api_key: str, **kwargs) -> 'BaseAIClient':
        """Create an AI client for the specified provider"""
        if provider == AIProvider.OPENAI:
            return OpenAIClient(api_key, **kwargs)
        elif provider == AIProvider.ANTHROPIC:
            return AnthropicClient(api_key, **kwargs)
        elif provider == AIProvider.OPENROUTER:
            return OpenRouterClient(api_key, **kwargs)
        else:
            raise ValueError(f"Unsupported provider: {provider}")

class BaseAIClient:
    """Base class for AI clients"""
    
    def __init__(self, api_key: str, **kwargs):
        self.api_key = api_key
        self.default_model = kwargs.get('default_model', 'gpt-4')
        
    def chat_completion(self, messages: List[AIMessage], model: str = None, tools: List[Dict[str, Any]] = None, **kwargs) -> AIResponse:
        """Generate chat completion with optional tool calling"""
        raise NotImplementedError
    
    def get_provider_name(self) -> str:
        """Get provider name"""
        raise NotImplementedError

class OpenAIClient(BaseAIClient):
    """OpenAI client implementation"""
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(api_key, **kwargs)
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=api_key)
            self.default_model = kwargs.get('default_model', 'gpt-4')
        except ImportError:
            raise ImportError("OpenAI library not installed. Run: pip install openai")
    
    def chat_completion(self, messages: List[AIMessage], model: str = None, tools: List[Dict[str, Any]] = None, **kwargs) -> AIResponse:
        """Generate OpenAI chat completion with tool calling support"""
        try:
            model = model or self.default_model
            
            openai_messages = [
                {"role": msg.role, "content": msg.content}
                for msg in messages
            ]
            
            # Prepare request parameters
            request_params = {
                "model": model,
                "messages": openai_messages,
                "temperature": kwargs.get('temperature', 0.7),
                "max_tokens": kwargs.get('max_tokens', None)
            }
            
            # Add tools if provided
            if tools:
                request_params["tools"] = tools
                request_params["tool_choice"] = kwargs.get('tool_choice', 'auto')
            
            response = self.client.chat.completions.create(**request_params)
            
            choice = response.choices[0]
            tool_calls = None
            
            # Extract tool calls if present
            if choice.message.tool_calls:
                tool_calls = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments
                        }
                    }
                    for tc in choice.message.tool_calls
                ]
            
            return AIResponse(
                content=choice.message.content or "",
                provider="openai",
                model=model,
                tokens_used=response.usage.total_tokens if response.usage else None,
                success=True,
                tool_calls=tool_calls,
                finish_reason=choice.finish_reason
            )
            
        except Exception as e:
            logger.error(f"OpenAI API error: {str(e)}")
            return AIResponse(
                content="",
                provider="openai",
                model=model or self.default_model,
                success=False,
                error=str(e)
            )
    
    def get_provider_name(self) -> str:
        return "openai"

class AnthropicClient(BaseAIClient):
    """Anthropic Claude client implementation"""
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(api_key, **kwargs)
        try:
            import anthropic
            self.client = anthropic.Anthropic(api_key=api_key)
            self.default_model = kwargs.get('default_model', 'claude-3-sonnet-20240229')
        except ImportError:
            raise ImportError("Anthropic library not installed. Run: pip install anthropic")
    
    def chat_completion(self, messages: List[AIMessage], model: str = None, tools: List[Dict[str, Any]] = None, **kwargs) -> AIResponse:
        """Generate Anthropic chat completion with tool calling support"""
        try:
            model = model or self.default_model
            
            # Convert messages to Anthropic format
            system_message = ""
            anthropic_messages = []
            
            for msg in messages:
                if msg.role == "system":
                    system_message = msg.content
                else:
                    anthropic_messages.append({
                        "role": msg.role,
                        "content": msg.content
                    })
            
            # Prepare request parameters
            request_params = {
                "model": model,
                "messages": anthropic_messages,
                "system": system_message if system_message else None,
                "temperature": kwargs.get('temperature', 0.7),
                "max_tokens": kwargs.get('max_tokens', 1024)
            }
            
            # Add tools if provided (convert OpenAI format to Anthropic format)
            if tools:
                anthropic_tools = []
                for tool in tools:
                    if tool.get("type") == "function":
                        func = tool["function"]
                        anthropic_tools.append({
                            "name": func["name"],
                            "description": func["description"],
                            "input_schema": func["parameters"]
                        })
                request_params["tools"] = anthropic_tools
            
            response = self.client.messages.create(**request_params)
            
            content = ""
            tool_calls = None
            
            # Extract content and tool calls
            for content_block in response.content:
                if content_block.type == "text":
                    content += content_block.text
                elif content_block.type == "tool_use":
                    if tool_calls is None:
                        tool_calls = []
                    tool_calls.append({
                        "id": content_block.id,
                        "type": "function",
                        "function": {
                            "name": content_block.name,
                            "arguments": json.dumps(content_block.input)
                        }
                    })
            
            return AIResponse(
                content=content,
                provider="anthropic",
                model=model,
                tokens_used=response.usage.input_tokens + response.usage.output_tokens if hasattr(response, 'usage') else None,
                success=True,
                tool_calls=tool_calls,
                finish_reason=response.stop_reason
            )
            
        except Exception as e:
            logger.error(f"Anthropic API error: {str(e)}")
            return AIResponse(
                content="",
                provider="anthropic",
                model=model or self.default_model,
                success=False,
                error=str(e)
            )
    
    def get_provider_name(self) -> str:
        return "anthropic"

class OpenRouterClient(BaseAIClient):
    """OpenRouter client for accessing various open models"""
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(api_key, **kwargs)
        self.base_url = "https://openrouter.ai/api/v1"
        self.default_model = kwargs.get('default_model', 'anthropic/claude-3-sonnet')
        self.site_url = kwargs.get('site_url', 'https://github.com/your-repo')
        self.app_name = kwargs.get('app_name', 'AI-Workflow-Library')
    
    def chat_completion(self, messages: List[AIMessage], model: str = None, tools: List[Dict[str, Any]] = None, **kwargs) -> AIResponse:
        """Generate OpenRouter chat completion with tool calling support"""
        try:
            model = model or self.default_model
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "HTTP-Referer": self.site_url,
                "X-Title": self.app_name,
                "Content-Type": "application/json"
            }
            
            openrouter_messages = [
                {"role": msg.role, "content": msg.content}
                for msg in messages
            ]
            
            data = {
                "model": model,
                "messages": openrouter_messages,
                "temperature": kwargs.get('temperature', 0.7),
                "max_tokens": kwargs.get('max_tokens', None)
            }
            
            # Add tools if provided
            if tools:
                data["tools"] = tools
                data["tool_choice"] = kwargs.get('tool_choice', 'auto')
            
            with httpx.Client() as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=data,
                    timeout=60.0
                )
                response.raise_for_status()
                
                result = response.json()
                choice = result['choices'][0]
                
                tool_calls = None
                if choice['message'].get('tool_calls'):
                    tool_calls = choice['message']['tool_calls']
                
                return AIResponse(
                    content=choice['message'].get('content', ''),
                    provider="openrouter",
                    model=model,
                    tokens_used=result.get('usage', {}).get('total_tokens'),
                    success=True,
                    tool_calls=tool_calls,
                    finish_reason=choice.get('finish_reason')
                )
                
        except Exception as e:
            logger.error(f"OpenRouter API error: {str(e)}")
            return AIResponse(
                content="",
                provider="openrouter",
                model=model or self.default_model,
                success=False,
                error=str(e)
            )
    
    def get_provider_name(self) -> str:
        return "openrouter"

class UnifiedAIClient:
    """Unified client that can automatically route to different providers"""
    
    def __init__(self, primary_provider: AIProvider = AIProvider.OPENAI, fallback_providers: List[AIProvider] = None):
        self.primary_provider = primary_provider
        self.fallback_providers = fallback_providers or []
        self.clients: Dict[AIProvider, BaseAIClient] = {}
        
        # Initialize clients based on available API keys
        self._initialize_clients()
    
    def _initialize_clients(self):
        """Initialize clients for available providers"""
        # OpenAI
        openai_key = os.getenv('OPENAI_API_KEY')
        if openai_key:
            try:
                self.clients[AIProvider.OPENAI] = AIClientFactory.create_client(
                    AIProvider.OPENAI, openai_key
                )
                logger.info("OpenAI client initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize OpenAI client: {e}")
        
        # Anthropic
        anthropic_key = os.getenv('ANTHROPIC_API_KEY')
        if anthropic_key:
            try:
                self.clients[AIProvider.ANTHROPIC] = AIClientFactory.create_client(
                    AIProvider.ANTHROPIC, anthropic_key
                )
                logger.info("Anthropic client initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize Anthropic client: {e}")
        
        # OpenRouter
        openrouter_key = os.getenv('OPENROUTER_API_KEY')
        if openrouter_key:
            try:
                self.clients[AIProvider.OPENROUTER] = AIClientFactory.create_client(
                    AIProvider.OPENROUTER, openrouter_key,
                    site_url=os.getenv('OPENROUTER_SITE_URL', 'https://github.com/your-repo'),
                    app_name=os.getenv('OPENROUTER_APP_NAME', 'AI-Workflow-Library')
                )
                logger.info("OpenRouter client initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize OpenRouter client: {e}")
    
    def chat_completion(self, messages: List[AIMessage], model: str = None, provider: AIProvider = None, tools: List[Dict[str, Any]] = None, **kwargs) -> AIResponse:
        """Generate chat completion with automatic fallback and tool calling"""
        # Determine which provider to use
        target_provider = provider or self.primary_provider
        providers_to_try = [target_provider] + [p for p in self.fallback_providers if p != target_provider]
        
        for prov in providers_to_try:
            if prov in self.clients:
                logger.info(f"Attempting completion with {prov.value}")
                response = self.clients[prov].chat_completion(messages, model, tools, **kwargs)
                
                if response.success:
                    return response
                else:
                    logger.warning(f"{prov.value} failed: {response.error}")
            else:
                logger.warning(f"{prov.value} client not available")
        
        # If all providers failed
        return AIResponse(
            content="",
            provider="none",
            model=model or "unknown",
            success=False,
            error="All AI providers failed or unavailable"
        )
    
    def get_available_providers(self) -> List[AIProvider]:
        """Get list of available providers"""
        return list(self.clients.keys())
    
    def is_provider_available(self, provider: AIProvider) -> bool:
        """Check if a provider is available"""
        return provider in self.clients
