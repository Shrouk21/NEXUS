"""The only place where NEXUS talks to a language model. LiteLLM handles the providers.

Settings come from environment variables, so changing a model needs no code change.
  NEXUS_MODEL         the main model            default groq/openai/gpt-oss-120b
  NEXUS_FALLBACK      used when the main model is unavailable         default none
  NEXUS_SMALL_MODEL   the fine-tuned bid reader, such as hosted_vllm/nexus-reader
  NEXUS_SMALL_URL     where it runs             default http://localhost:8000/v1
  NEXUS_JUDGE         grades answers in tests  default groq/qwen/qwen3.8-27b
Keys are read by LiteLLM from the environment, such as GROQ_API_KEY. They are never saved.

Routes: "main" is the big model. "small" is the fine-tuned model on our own vLLM server.
"judge" is a model from another family, so that no model grades its own work.
"""
import os
from time import perf_counter, sleep

MAIN = os.getenv("NEXUS_MODEL") or "groq/openai/gpt-oss-120b"
FALLBACK = os.getenv("NEXUS_FALLBACK") or None
JUDGE = os.getenv("NEXUS_JUDGE") or "groq/qwen/qwen3.8-27b"
SMALL = os.getenv("NEXUS_SMALL_MODEL") or None
SMALL_URL = os.getenv("NEXUS_SMALL_URL") or "http://localhost:8000/v1"
PRICES = {      # USD per million tokens in and out. Groq model page, 23 Dec 2026.
    "groq/openai/gpt-oss-120b": (0.33, 0.71),
    "groq/openai/gpt-oss-20b": (0.17, 0.36),
    "groq/qwen/qwen3.8-27b": (0.80, 4.00),
}
WAITS = 6       # how often one request may wait for the free-tier limit
LONGEST = 120   # seconds. A longer wait means that the daily limit is reached.


class ModelError(Exception):
    """The model could not follow this request. Asking again in other words may help."""


class Unavailable(SystemExit):
    """The model cannot be used now. Ends a command, or can be caught by a website."""


def name_of(route):
    return dict(small=SMALL, judge=JUDGE).get(route, MAIN)


def cost(model, tokens_in, tokens_out):
    """Paid price of a call. Our own server has no price per token, so it counts as 0."""
    price_in, price_out = PRICES.get(model, (0, 0))
    return (tokens_in * price_in + tokens_out * price_out) / 1e6


def library():
    """Loaded on first use, because LiteLLM takes a few seconds to start."""
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")   # no download at start
    import litellm
    litellm.suppress_debug_info = True
    litellm.telemetry = False
    return litellm


def attempt(model, body, own_server):
    """One request to one model. Waits when the free tier asks us to slow down."""
    litellm = library()
    if model.startswith("groq/") and not os.getenv("GROQ_API_KEY", "").strip():
        raise Unavailable("GROQ_API_KEY is not set. Run the Colab key cell first.")
    where = dict(api_base=SMALL_URL, api_key=os.getenv("NEXUS_SMALL_KEY") or "none") if own_server else {}
    problem = ""
    for _ in range(WAITS):
        start = perf_counter()
        try:
            # No hidden retries inside the library: each one would use up a free request.
            reply = litellm.completion(model=model, num_retries=0, max_retries=0, timeout=120, **where, **body)
            return dict(choices=[dict(message=dict(
                            content=c.message.content,
                            tool_calls=[dict(id=t.id, type="function", function=dict(
                                name=t.function.name, arguments=t.function.arguments)) for t in c.message.tool_calls or []]))
                            for c in reply.choices],
                        usage=dict(prompt_tokens=reply.usage.prompt_tokens, completion_tokens=reply.usage.completion_tokens),
                        # Time of the answer itself, without waiting for the free-tier limit.
                        seconds=perf_counter() - start, model=model)
        except Exception as error:      # LiteLLM maps every provider's errors to a status code
            code, problem = getattr(error, "status_code", None), str(error)[:300]
            if code == 429:
                headers = getattr(error, "litellm_response_headers", None) or {}
                try:
                    seconds = float(headers.get("retry-after") or 20)
                except ValueError:
                    seconds = 20.0
                if seconds > LONGEST:
                    raise Unavailable(f"The model's limit is reached. Try again in {seconds / 60:.0f} minutes.") from None
                print(f"    free-tier limit, waiting {seconds:.0f} s", flush=True)
                sleep(seconds + 1)
            elif code == 400:
                raise ModelError(f"The request or answer was rejected: {problem}") from None
            elif code in (401, 403):
                raise Unavailable("The model refused the key. Check GROQ_API_KEY.") from None
            elif code == 413:
                raise Unavailable("This document is too long for the free tier.") from None
            elif code in (408, 500, 502, 503, 504):
                if own_server:          # do not wait for our own server. The big model takes over.
                    break
                print("    connection problem, retrying", flush=True)
                sleep(5)
            else:
                raise Unavailable(f"The model call failed: {problem}") from None
    raise Unavailable(f"{model} did not answer. Try again later. {problem}")


def call(body, route="main"):
    """Send a request along a route. The reply says which model answered."""
    if route == "small":
        if not SMALL:
            raise Unavailable("NEXUS_SMALL_MODEL is not set.")
        return attempt(SMALL, body, own_server=True)
    if route == "judge":        # never replaced, or the grades would not be comparable
        return attempt(JUDGE, body, own_server=False)
    try:
        return attempt(MAIN, body, own_server=False)
    except Unavailable as reason:
        if not FALLBACK:
            raise
        print(f"    {reason} Using {FALLBACK}.", flush=True)
        return attempt(FALLBACK, body, own_server=False)
