# baseline.py: the naive version. Sends the WHOLE knowledge base every time.
import glob
import json
import os
import socket
import sys
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


MODEL = "gemini-3.1-flash-lite"
REQUEST_TIMEOUT_S = 30
GENERATION_CONFIG = {"maxOutputTokens": 1024}


def load_kb():
    text = ""
    for path in sorted(glob.glob("kb/*")):
        text += open(path, encoding="utf-8").read() + "\n"
    return text


def load_api_key():
    """Read GEMINI_API_KEY from the environment or a local .env file."""
    if not os.environ.get("GEMINI_API_KEY"):
        env_path = Path(".env")
        if env_path.is_file():
            for line in env_path.read_text(encoding="utf-8-sig").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue

                name, value = line.split("=", 1)
                if name.strip() == "GEMINI_API_KEY":
                    value = value.strip().strip("'\"")
                    if value:
                        os.environ["GEMINI_API_KEY"] = value
                    break

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing or empty. Set it in .env before running."
        )
    return api_key


def retry_delay(retry_after):
    """Parse Retry-After as seconds or an HTTP date; default to 20 seconds."""
    if retry_after is None:
        return 20

    try:
        delay = float(retry_after)
    except ValueError:
        try:
            retry_time = parsedate_to_datetime(retry_after)
            if retry_time.tzinfo is None:
                retry_time = retry_time.replace(tzinfo=timezone.utc)
            delay = retry_time.timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            return 20

    if delay > 60:
        raise RuntimeError(
            f"Retry-After is {delay:.1f} seconds; refusing to wait over 60 seconds."
        )
    return max(0, delay)


SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew coffee.
Answer ONLY using the knowledge base below. If the answer is not in it, say you are not sure and offer to connect the customer to the support team.
Never give medical advice.
KNOWLEDGE BASE:
{kb}
"""


def call_llm_details(system, user):
    """Return text, raw usage metadata, token counts, and response status."""
    api_key = load_api_key()
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{MODEL}:generateContent"
    )
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"parts": [{"text": user}]}],
        "generationConfig": GENERATION_CONFIG,
    }
    request = Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    retried_429 = False
    retry_wait_s = 0
    attempts = 0
    transient_attempts = 0

    while True:
        attempts += 1
        request_start = time.monotonic()
        try:
            with urlopen(request, timeout=REQUEST_TIMEOUT_S) as response:
                result = json.loads(response.read().decode("utf-8"))
            break
        except HTTPError as error:
            if error.code == 429 and not retried_429:
                wait_s = retry_delay(error.headers.get("Retry-After"))
                retried_429 = True
                time.sleep(wait_s)
                retry_wait_s += wait_s
                continue

            if error.code == 429:
                raise RuntimeError(
                    f"Gemini request failed with HTTP 429 after {attempts} attempts."
                ) from None

            if error.code in (500, 502, 503, 504):
                retry_wait_s += time.monotonic() - request_start
                transient_attempts += 1
                if transient_attempts >= 3:
                    raise RuntimeError(
                        f"Gemini request failed with HTTP {error.code} "
                        f"after {attempts} attempts."
                    ) from None
                time.sleep(5)
                retry_wait_s += 5
                continue

            error_body = error.read(300).decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Gemini request failed with HTTP {error.code}: {error_body}"
            ) from None
        except (TimeoutError, socket.timeout, URLError) as error:
            is_timeout = isinstance(error, (TimeoutError, socket.timeout))
            if isinstance(error, URLError):
                is_timeout = isinstance(
                    error.reason, (TimeoutError, socket.timeout)
                )
            if not is_timeout:
                raise RuntimeError(f"Gemini request failed: {error}") from None

            retry_wait_s += time.monotonic() - request_start
            transient_attempts += 1
            if transient_attempts >= 3:
                raise RuntimeError(
                    f"Gemini request failed with timeout after {attempts} "
                    f"attempts: {error}"
                ) from None
            time.sleep(5)
            retry_wait_s += 5

    candidates = result.get("candidates", [])
    candidate = candidates[0] if candidates else {}
    content = candidate.get("content") or {}
    parts = content.get("parts", [])
    answer_text = "".join(part.get("text", "") for part in parts)

    usage = result.get("usageMetadata")
    usage_for_counts = usage or {}
    input_tokens = usage_for_counts.get("promptTokenCount")
    candidates_tokens = usage_for_counts.get("candidatesTokenCount")
    thinking_tokens = usage_for_counts.get("thoughtsTokenCount", 0)
    if candidates_tokens is None:
        output_tokens = None
    else:
        output_tokens = candidates_tokens + thinking_tokens

    finish_reason = candidate.get("finishReason")
    block_reason = (result.get("promptFeedback") or {}).get("blockReason")
    total_tokens = usage_for_counts.get("totalTokenCount")

    if not answer_text:
        print(
            "Warning: Gemini returned no answer text "
            f"(finish_reason={finish_reason}, block_reason={block_reason})."
        )

    return {
        "text": answer_text,
        "usage_metadata": usage,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "candidates_tokens": candidates_tokens,
        "thinking_tokens": thinking_tokens,
        "cached_tokens": usage_for_counts.get("cachedContentTokenCount"),
        "total_tokens": total_tokens,
        "retried_429": retried_429,
        "retry_wait_s": retry_wait_s,
        "attempts": attempts,
        "finish_reason": finish_reason,
        "block_reason": block_reason,
    }


def call_llm(system, user):
    """Keep the starter contract: return (answer_text, input_tokens, output_tokens)."""
    details = call_llm_details(system, user)
    return (
        details["text"],
        details["input_tokens"],
        details["output_tokens"],
    )


def answer(question):
    kb = load_kb()
    start = time.time()
    details = call_llm_details(SYSTEM_PROMPT.format(kb=kb), question)
    result = {
        "question": question,
        "answer": details["text"],
        "input_tokens": details["input_tokens"],
        "output_tokens": details["output_tokens"],
        "candidates_tokens": details["candidates_tokens"],
        "thinking_tokens": details["thinking_tokens"],
        "cached_tokens": details["cached_tokens"],
        "total_tokens": details["total_tokens"],
        "usage_metadata": details["usage_metadata"],
        "retried_429": details["retried_429"],
        "retry_wait_s": details["retry_wait_s"],
        "attempts": details["attempts"],
        "finish_reason": details["finish_reason"],
        "block_reason": details["block_reason"],
        "latency_s": round(time.time() - start, 2),
    }
    return result


def write_results(path, results):
    with open(path, "w", encoding="utf-8") as output:
        json.dump(results, output, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    questions = [
        question.strip()
        for question in open("eval/questions.txt", encoding="utf-8")
        if question.strip()
    ]
    results = []

    for question in questions:
        try:
            results.append(answer(question))
        except Exception as error:
            write_results("results_baseline.partial.json", results)
            print(f"Failed question: {question}")
            print(f"Error: {error}")
            sys.exit(1)

    write_results("results_baseline.json", results)
    print("done:", len(results), "questions")
