"""Single offline completion boundary for navigation, reasoning and drafting."""
from functools import lru_cache
from pathlib import Path
from threading import Lock

MODEL = Path(__file__).resolve().parents[1] / ".data" / "Qwen3-0.6B-Q8_0.gguf"
NAME = "Qwen3-0.6B"
LOCK = Lock()


@lru_cache(maxsize=1)
def load_model():
    from llama_cpp import Llama
    return Llama(model_path=str(MODEL), n_ctx=1536, n_threads=5, n_batch=384, verbose=False)


def complete(system: str, user: str, grammar: str, limit: int) -> str:
    """Caller holds LOCK across a full sequence. No endpoint or keys are read."""
    from llama_cpp import LlamaGrammar
    prompt = (f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}\n/no_think<|im_end|>\n"
              "<|im_start|>assistant\n<think>\n\n</think>\n\n")
    constraint = LlamaGrammar.from_string(grammar, verbose=False)
    raw = load_model()(prompt, max_tokens=limit, temperature=0, grammar=constraint)
    return raw["choices"][0]["text"].strip()
