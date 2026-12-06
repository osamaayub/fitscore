"""One place that knows about providers. The rest of the app only sees a LangChain chat model,
so switching between free Groq, free Gemini, local Ollama or a paid provider is a .env change."""

from langchain_core.language_models import BaseChatModel

from app.config import Settings


def chat_model(s: Settings) -> BaseChatModel:
    # Vercel stops a function at 60 s, so each call gets 25 s and one SDK retry (rate limits).
    common = {"temperature": 0, "max_retries": 1, "timeout": 25}
    if s.llm_provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=s.model, api_key=s.anthropic_api_key, max_tokens=4096, **common)
    if s.llm_provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=s.model, api_key=s.openai_api_key, **common)
    if s.llm_provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(model=s.model, api_key=s.groq_api_key, **common)
    if s.llm_provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=s.model, google_api_key=s.google_api_key, temperature=0, max_retries=2)
    from langchain_ollama import ChatOllama

    return ChatOllama(model=s.model, base_url=s.ollama_base_url, temperature=0)
