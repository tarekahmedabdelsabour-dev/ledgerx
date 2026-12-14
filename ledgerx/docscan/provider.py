"""The one place that knows how to ask a reading service. Today: Claude (picture or PDF in, one forced tool call out).
A SaaS invoice-OCR service can be added as another class with the same `extract` and chosen in `get_provider`."""
import base64

from ledgerx.ai.engine import AIError
from ledgerx.docscan import engine


class AnthropicVision:
	def __init__(self, post, model, max_tokens=2000):
		self.post, self.model, self.max_tokens = post, model, max_tokens

	def extract(self, data, media_type, doc_type, lang="ar"):
		"""(fields as the model returned them, usage). Raises AIError."""
		if media_type not in engine.MEDIA_TYPES or not engine.size_ok(media_type, len(data or b"")):
			raise AIError("bad", "file type or size")
		kind = "document" if media_type == "application/pdf" else "image"
		block = {"type": kind, "source": {"type": "base64", "media_type": media_type, "data": base64.b64encode(data).decode()}}
		payload = {
			"model": self.model, "max_tokens": self.max_tokens, "system": engine.instructions(doc_type, lang),
			"tools": [{"name": engine.TOOL_NAME, "description": "Record the fields printed on the document.", "input_schema": engine.tool_schema()}],
			"tool_choice": {"type": "tool", "name": engine.TOOL_NAME},
			"messages": [{"role": "user", "content": [block, {"type": "text", "text": "Read this document and call record_document."}]}],
		}
		resp = self.post(payload)
		if resp.get("stop_reason") == "max_tokens":
			raise AIError("bad", "answer cut off")
		call = next((b for b in resp.get("content") or [] if b.get("type") == "tool_use" and b.get("name") == engine.TOOL_NAME), None)
		fields = call.get("input") if call else None
		if not isinstance(fields, dict):
			raise AIError("bad", "no tool call")
		u = resp.get("usage") or {}
		return fields, {"input": u.get("input_tokens", 0) or 0, "output": u.get("output_tokens", 0) or 0}


def get_provider(name, post, model, max_tokens):
	if name == "anthropic":
		return AnthropicVision(post, model, max_tokens)
	raise ValueError("unknown reading provider: %s" % name)
