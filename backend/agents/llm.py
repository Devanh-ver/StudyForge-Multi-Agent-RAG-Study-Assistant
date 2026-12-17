import json
import logging
from openai import APIStatusError, OpenAI
from backend.config import get_settings

log=logging.getLogger(__name__)

def client() -> OpenAI:
    cfg=get_settings()
    if not cfg.llm_api_key: raise RuntimeError("LLM_API_KEY is not configured. Copy .env.example to .env and add a supported LLM API key.")
    return OpenAI(api_key=cfg.llm_api_key,base_url=cfg.llm_base_url,timeout=cfg.llm_timeout_seconds)

def json_completion(system: str,user: str) -> dict:
    cfg=get_settings(); api=client()
    models=[cfg.llm_model]
    if cfg.llm_fallback_model and cfg.llm_fallback_model not in models:models.append(cfg.llm_fallback_model)
    response=None
    for index,model in enumerate(models):
        try:
            response=api.chat.completions.create(model=model,temperature=0.2,
              response_format={"type":"json_object"},messages=[{"role":"system","content":system},{"role":"user","content":user}])
            break
        except APIStatusError as exc:
            transient=exc.status_code in (429,500,502,503,504)
            if not transient or index==len(models)-1:raise
            log.warning("LLM model returned HTTP %s; retrying with configured fallback model",exc.status_code)
    if response is None:raise RuntimeError("No configured LLM model returned a response")
    content=response.choices[0].message.content or "{}"
    try:return json.loads(content)
    except json.JSONDecodeError as exc:raise RuntimeError(f"LLM returned invalid JSON: {exc}") from exc
