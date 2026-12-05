import json
from openai import OpenAI
from backend.config import get_settings

def client() -> OpenAI:
    cfg=get_settings()
    if not cfg.llm_api_key: raise RuntimeError("LLM_API_KEY is not configured. Copy .env.example to .env and add a supported LLM API key.")
    return OpenAI(api_key=cfg.llm_api_key,base_url=cfg.llm_base_url,timeout=cfg.llm_timeout_seconds)

def json_completion(system: str,user: str) -> dict:
    cfg=get_settings(); response=client().chat.completions.create(model=cfg.llm_model,temperature=0.2,
      response_format={"type":"json_object"},messages=[{"role":"system","content":system},{"role":"user","content":user}])
    content=response.choices[0].message.content or "{}"
    try:return json.loads(content)
    except json.JSONDecodeError as exc:raise RuntimeError(f"LLM returned invalid JSON: {exc}") from exc
