"""Every Claude call goes through here: one model, cost tracking, an optional spending cap."""
import json, os
import anthropic, httpx2
from . import config

LEDGER = config.RUNTIME / "spend.json"


class Unavailable(Exception):
    """Claude cannot answer now. reason: key, budget, busy, refused or error."""
    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}"); self.reason = reason


class LLM:
    def __init__(self, cap_usd=None):
        self.cap, self._client = cap_usd, None
        self.spent = json.loads(LEDGER.read_text())["usd"] if LEDGER.exists() else 0.0

    def client(self):
        if not self._client:
            if not os.getenv("ANTHROPIC_API_KEY"): os.environ.pop("ANTHROPIC_API_KEY", None)   # an empty line in .env is not a key
            self._client = anthropic.AsyncAnthropic(timeout=30.0, max_retries=2)
        return self._client

    def _bill(self, u):
        p = config.PRICE
        usd = (u.input_tokens * p["input"] + u.output_tokens * p["output"] + (u.cache_creation_input_tokens or 0) * p["cache_write"] + (u.cache_read_input_tokens or 0) * p["cache_read"]) / 1e6
        self.spent += usd; LEDGER.write_text(json.dumps({"usd": round(self.spent, 6)}))
        return usd

    async def _guard(self, make):
        if self.cap is not None and self.spent >= self.cap: raise Unavailable("budget", f"${self.spent:.3f} spent")
        try: return await make()
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e: raise Unavailable("key", type(e).__name__)
        except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e: raise Unavailable("busy", type(e).__name__)   # after the SDK's two retries
        except httpx2.HTTPError as e: raise Unavailable("busy", type(e).__name__)              # connection dropped mid-reply
        except anthropic.APIStatusError as e: raise Unavailable("error", f"{e.status_code} {e.message}")
        except (anthropic.AnthropicError, TypeError) as e: raise Unavailable("key" if "auth" in str(e).lower() or "credential" in str(e).lower() else "error", str(e))

    async def json(self, system, user, schema, max_tokens=3000, meter=None, think=True):
        """Small structured call used for understanding, grading, summarising and judging."""
        async def go():
            return await self.client().messages.create(model=config.MODEL, max_tokens=max_tokens, messages=[{"role": "user", "content": user}],
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}}, **({} if think else {"thinking": {"type": "disabled"}}))
        r = await self._guard(go); usd = self._bill(r.usage)
        if meter is not None: meter.append(usd)
        if r.stop_reason == "refusal": raise Unavailable("refused")
        if r.stop_reason != "end_turn": raise Unavailable("error", str(r.stop_reason))
        try: return json.loads(next(b.text for b in reversed(r.content) if b.type == "text"))
        except (ValueError, StopIteration) as e: raise Unavailable("error", f"bad JSON: {e}")

    async def stream(self, system, tools, messages, meter=None, max_tokens=4000, think=False):
        """Yields text pieces, then the final message object as the last item."""
        async def open_():
            m = self.client().messages.stream(model=config.MODEL, max_tokens=max_tokens, tools=tools, messages=messages,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}], output_config={"effort": "low"}, **({} if think else {"thinking": {"type": "disabled"}}))
            return m, await m.__aenter__()
        manager, s = await self._guard(open_)
        try:
            it = s.text_stream.__aiter__()
            while True:
                try: piece = await self._guard(it.__anext__)
                except StopAsyncIteration: break
                yield piece
            final = await self._guard(s.get_final_message)
        finally: await manager.__aexit__(None, None, None)
        usd = self._bill(final.usage)
        if meter is not None: meter.append(usd)
        yield final
