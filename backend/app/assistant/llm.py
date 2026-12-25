from dataclasses import dataclass

from app.core.config import get_settings
from app.core.exceptions import ApplicationError


@dataclass(frozen=True, slots=True)
class GroundedLLMResponse:
    text: str
    model_name: str


class GeminiLLMService:
    def __init__(self, *, api_key: str | None = None, model_name: str | None = None) -> None:
        settings = get_settings()
        resolved_key = api_key
        if resolved_key is None:
            key_setting = getattr(settings, "gemini_api_key", None)
            resolved_key = key_setting.get_secret_value() if hasattr(key_setting, "get_secret_value") else key_setting
        if not resolved_key:
            raise ApplicationError(
                503,
                "gemini_not_configured",
                "Gemini API key is not configured",
            )
        self._api_key = resolved_key
        self.model_name = model_name or settings.gemini_model

    def generate(self, *, system_instructions: str, evidence_context: str, user_question: str) -> GroundedLLMResponse:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ApplicationError(
                503,
                "gemini_sdk_unavailable",
                "The Google Gen AI SDK is not installed",
            ) from exc


        prompt = (
            "### RETRIEVED CONTEXT\n"
            f"{evidence_context.strip() if evidence_context.strip() else 'NO VERIFIED CONTEXT AVAILABLE'}\n\n"
            "### USER QUESTION\n"
            f"{user_question}\n\n"
            "Follow the system instructions. Use context or verified backend data only. "
            "Never invent market statistics or treat missing evidence as a fact."
        )
        candidates = dict.fromkeys([self.model_name, get_settings().gemini_fallback_model])
        failure = None
        for model in filter(None, candidates):
            try:
                options = types.HttpOptions(timeout=30000, retry_options=types.HttpRetryOptions(attempts=1))
                with genai.Client(api_key=self._api_key, http_options=options) as client:
                    result = client.models.generate_content(
                        model=model, contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=system_instructions, temperature=0.2, max_output_tokens=900,
                        ),
                    )
                text = result.text
                if text and text.strip():
                    return GroundedLLMResponse(text=text.strip(), model_name=model)
            except Exception as exc:
                failure = exc
                if getattr(exc, "code", None) in {400, 401, 403, 429}:
                    break
        raise ApplicationError(
            502, "gemini_request_failed", "Gemini could not generate a response"
        ) from failure
