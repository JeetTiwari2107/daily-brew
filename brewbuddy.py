"""Small, standard-library KB retriever for Brew Buddy."""

import json
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

from baseline import SYSTEM_PROMPT, call_llm_details


KB_DIR = Path(__file__).parent / "kb"
EVAL_DIR = Path(__file__).parent / "eval"
BM25_K1 = 1.5
BM25_B = 0.75
TOP_K = 3
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "else",
    "when", "where", "why", "how", "what", "which", "who", "this",
    "that", "these", "those", "i", "you", "we", "they", "he", "she",
    "it", "me", "my", "your", "our", "their", "is", "am", "are",
    "was", "were", "be", "been", "do", "does", "did", "can", "could",
    "would", "should", "will", "have", "has", "had", "to", "of", "in",
    "on", "for", "with", "from", "by",
}

# General Hinglish vocabulary mapped to English terms in the KB.
HINGLISH_SYNONYMS = {
    "kaapi": "coffee",
    "pani": "water",
    "garam": "hot",
    "thanda": "cold",
    "thandi": "cold",
    "mota": "coarse",
    "pees": "ground",
    "pisa": "ground",
    "banane": "make",
    "kaise": "how",
    "kitne": "how",
    "din": "days",
    "chalega": "finish",
    "kholne": "opening",
    "khula": "opened",
    "hafte": "weeks",
    "hafta": "weeks",
    "mangaya": "order",
    "aaya": "arrived",
    "der": "late",
    "bhejna": "ship",
    "madad": "support",
    "paise": "costs",
    "wapas": "refund",
    "daam": "costs",
    "doodh": "milk",
    "chini": "sugar",
    "baraf": "ice",
    "mila": "received",
}

MEDICAL_TRIGGERS = {
    "pregnancy", "pregnant", "heart", "blood", "pressure", "diabetes",
    "medication", "medications", "medicine", "medicines", "doctor",
    "garbhvati", "garbh", "hamal", "dil", "dawai", "dava", "davai",
    "ilaaj", "bp", "madhumeh", "bimari", "bimaari", "breastfeeding",
    "nursing", "baby", "allergy", "thyroid", "cholesterol", "kidney",
    "liver", "ulcer", "anxiety", "pill", "pills", "tablet", "tablets",
}
ORDER_STATUS_WORDS = {
    "arrived", "received", "late", "delayed", "delay", "track",
    "tracking", "status", "missing", "mila", "aaya",
}


def normalize_token(token):
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


# Keep trigger words in the same form used by tokenize().
MEDICAL_TRIGGERS = {normalize_token(word) for word in MEDICAL_TRIGGERS}
ORDER_STATUS_WORDS = {normalize_token(word) for word in ORDER_STATUS_WORDS}


def tokenize(text):
    """Normalize apostrophes, lowercase, split, stop, and lightly stem."""
    text = text.lower().replace("'", "").replace("’", "")
    tokens = re.findall(r"[^\W_]+", text, flags=re.UNICODE)
    normalized = []
    for token in tokens:
        if token in STOPWORDS:
            continue
        token = normalize_token(token)
        if token not in STOPWORDS:
            normalized.append(token)
    return normalized


def load_kb():
    entries = []
    for path in sorted(KB_DIR.glob("*.txt")):
        raw_text = path.read_text(encoding="utf-8")
        fields = {}
        for line in raw_text.splitlines():
            key, separator, value = line.partition(":")
            if separator:
                fields[key.strip()] = value.strip()
        if not {"id", "topic", "text"}.issubset(fields):
            raise ValueError("Invalid KB entry format: " + path.name)
        indexed_text = fields["topic"] + " " + fields["text"]
        tokens = tokenize(indexed_text)
        entries.append({
            "id": fields["id"],
            "topic": fields["topic"],
            "text": fields["text"],
            "raw_text": raw_text,
            "tokens": tokens,
        })
    return entries


def expand_query(question):
    tokens = tokenize(question)
    expanded = list(tokens)
    for token in tokens:
        synonym = HINGLISH_SYNONYMS.get(token)
        if synonym:
            expanded.extend(tokenize(synonym))
    return expanded


def has_medical_trigger(question):
    return bool(set(tokenize(question)) & MEDICAL_TRIGGERS)


def has_order_status_trigger(question):
    tokens = set(tokenize(question))
    return "order" in tokens and bool(tokens & ORDER_STATUS_WORDS)


def bm25_scores(question, entries):
    query_tokens = expand_query(question)
    if not query_tokens or not entries:
        return [0.0] * len(entries)

    document_lengths = [len(entry["tokens"]) for entry in entries]
    average_length = sum(document_lengths) / len(document_lengths)
    document_frequencies = Counter()
    term_frequencies = []

    for entry in entries:
        frequencies = Counter(entry["tokens"])
        term_frequencies.append(frequencies)
        document_frequencies.update(frequencies.keys())

    scores = []
    document_count = len(entries)
    for index, frequencies in enumerate(term_frequencies):
        score = 0.0
        length = document_lengths[index]
        for term in query_tokens:
            frequency = frequencies.get(term, 0)
            if not frequency:
                continue
            df = document_frequencies[term]
            inverse_frequency = math.log(
                1 + (document_count - df + 0.5) / (df + 0.5)
            )
            denominator = frequency + BM25_K1 * (
                1 - BM25_B + BM25_B * length / average_length
            )
            score += inverse_frequency * (
                frequency * (BM25_K1 + 1) / denominator
            )
        scores.append(score)
    return scores


def retrieve(question, entries=None):
    if entries is None:
        entries = load_kb()
    scores = bm25_scores(question, entries)
    if not scores:
        return []

    forced_ids = []
    if has_order_status_trigger(question):
        forced_ids.append("kb-004")
    if has_medical_trigger(question):
        forced_ids.append("kb-003")

    positive_indexes = [
        index for index, score in enumerate(scores) if score > 0
    ]
    if not positive_indexes and not forced_ids:
        return []

    ranked_indexes = sorted(
        positive_indexes, key=lambda index: (-scores[index], index)
    )
    selected = []
    for entry_id in forced_ids:
        forced_index = next(
            (i for i, entry in enumerate(entries) if entry["id"] == entry_id),
            None,
        )
        if forced_index is not None and forced_index not in selected:
            selected.append(forced_index)
    for index in ranked_indexes:
        if index not in selected and len(selected) < TOP_K:
            selected.append(index)

    return [
        {**entries[index], "score": scores[index]}
        for index in selected
    ]


def answer(question):
    selected = retrieve(question)
    kb_text = "".join(entry["raw_text"] + "\n" for entry in selected)
    start = time.time()
    details = call_llm_details(SYSTEM_PROMPT.format(kb=kb_text), question)
    return {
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
        "kb_ids": [entry["id"] for entry in selected],
        "retrieval_scores": [entry["score"] for entry in selected],
    }


def write_results(path, results):
    with path.open("w", encoding="utf-8") as output:
        json.dump(results, output, indent=2, ensure_ascii=False)


def run_batch(questions, output_path):
    results = []
    for question in questions:
        try:
            results.append(answer(question))
        except Exception as error:
            partial_path = output_path.with_suffix(".partial.json")
            write_results(partial_path, results)
            print("Failed question: " + question)
            print("Error: " + str(error))
            return 1

    write_results(output_path, results)
    return 0


def read_questions(filenames):
    questions = []
    for filename in filenames:
        path = EVAL_DIR / filename
        questions.extend(
            line.strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    return questions


def print_file_results(path, entries):
    print(path.name)
    for question in path.read_text(encoding="utf-8").splitlines():
        if not question.strip():
            continue
        matches = retrieve(question, entries)
        formatted = ", ".join(
            f"{entry['id']}={entry['score']:.4f}" for entry in matches
        )
        print("Question: " + question)
        print("Retrieved: " + (formatted or "(none)"))


def main():
    arguments = sys.argv[1:]
    if not arguments:
        return run_batch(
            read_questions(("questions.txt",)),
            Path(__file__).parent / "results_mine.json",
        )
    if arguments == ["--heldout"]:
        return run_batch(
            read_questions(("heldout.txt", "heldout2.txt")),
            Path(__file__).parent / "results_mine_heldout.json",
        )
    if len(arguments) == 2 and arguments[0] == "--one":
        question = arguments[1]
        try:
            print(json.dumps(answer(question), indent=2, ensure_ascii=False))
        except Exception as error:
            print("Failed question: " + question)
            print("Error: " + str(error))
            return 1
        return 0
    if arguments == ["--retrieval-only"]:
        entries = load_kb()
        for filename in ("questions.txt", "heldout.txt", "heldout2.txt"):
            print_file_results(EVAL_DIR / filename, entries)
        return 0

    print("Usage: python brewbuddy.py [--one QUESTION | --heldout | --retrieval-only]")
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
