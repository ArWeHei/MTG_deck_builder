"""Factory for constructing provider-specific chat models."""

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from mtg_deckbuilder.config import Settings
from mtg_deckbuilder.llm.prompts import DECKBUILDING_CONTEXT_PROMPT


def get_chat_model(settings: Settings) -> BaseChatModel:
    """Build a chat model for the configured provider.

    Args:
        settings: Runtime settings including provider, model name, and API keys.

    Returns:
        BaseChatModel: Configured LangChain chat model instance.

    Raises:
        ValueError: If the configured provider is unsupported.
    """

    provider = settings.llm_provider.lower()
    if provider == "openai":
        return ChatOpenAI(model=settings.llm_model, api_key=settings.openai_api_key)
    if provider == "anthropic":
        return ChatAnthropic(model=settings.llm_model, api_key=settings.anthropic_api_key)
    if provider == "google":
        return ChatGoogleGenerativeAI(model=settings.llm_model, google_api_key=settings.google_api_key)
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")


def get_deckbuilding_system_prompt() -> str:
    """Get the MTG deckbuilding context prompt for use as a system message.

    Returns:
        str: The comprehensive deckbuilding context prompt.
    """
    return DECKBUILDING_CONTEXT_PROMPT
