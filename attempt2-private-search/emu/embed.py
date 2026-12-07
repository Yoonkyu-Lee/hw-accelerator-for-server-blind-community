"""Build shelf and query vectors with the fixed sentence model. This is the only file in this idea branch with external Python dependencies.

Source: CPython standard library documentation, Python Software Foundation License v2.
Embeddings use Xenova's ONNX conversion of intfloat/multilingual-e5-small (MIT).
The committed queries.jsonl embeddings were computed from the original Korean wording of QUESTIONS (see git history);
QUESTIONS now holds English translations, so rerunning this script changes the query embeddings.
"""
import argparse
import json
import re
from hashlib import file_digest
from html import unescape
from pathlib import Path

from params import SEARCH_DOCS_PER_GROUP, SEARCH_GROUPS, SEARCH_VALUE_BITS
from search import quantize

MODEL = "https://huggingface.co/Xenova/multilingual-e5-small/tree/761b726dd34fb83930e26aab4e9ac3899aa1fa78"
DOCS = "https://docs.python.org/3.14/library/"
LICENSE = "https://docs.python.org/3.14/license.html#python-software-foundation-license-version-2"
MODEL_FILES = {
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}
SIGNATURE_END = r"(?:(?!</dt>).)*</dt>"
ENTRY = re.compile(r'<dt class="sig sig-object py" id="([^"]+)">' + SIGNATURE_END
                   + r"(?:\s*<dt\b[^>]*>" + SIGNATURE_END + r")*\s*<dd>\s*<p>(.*?)</p>", re.S)
TAGS = re.compile(r"<[^>]*>")
QUESTIONS = (
    "How do I read a comma-separated table and access each row by column name?",
    "I want to list the names of the files inside an archive.",
    "How do I convert a time with a time zone to another country's local time?",
    "I want to group adjacent items in order by a common key.",
    "How do I get the match for a named group in a regular expression?",
    "How can a consumer safely receive work produced by several threads?",
    "I want to split a URL's query string into keys and values.",
    "I need a dictionary that fills in a default value when a key is missing.",
    "How do I recursively find entries matching a file name pattern across several paths?",
    "How do I restore a serialized object from bytes?",
    "How do I check in a test that the intended exception was raised?",
    "How do I define a command-line option that takes a value several times?",
    "How do I receive a datagram on a socket together with the sender's address?",
    "I want to create a temporary directory, use it, and have it cleaned up automatically.",
    "I want to wait for several coroutines to finish together in an event loop.",
    "How do I record the stack of a failed run as a string?",
    "I want to compute how similar two strings are.",
    "How do I make a URL-safe token from cryptographically secure random numbers?",
    "I want to parse a date string according to a format.",
    "Which data structure lets me insert values and take out the smallest one first?",
    "How do I read a file's modification date and permissions?",
    "How do I compute exactly with fractions and get them in lowest terms?",
    "How do I run another program and read only its standard output?",
    "How do I pass named parameters to SQL?",
)


def load_embedder(model_dir):
    """Apply the published model's retrieval prefixes, masked mean pooling, and normalization."""
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    for name, digest in MODEL_FILES.items():
        with (model_dir / name).open("rb") as file:
            if file_digest(file, "sha256").hexdigest() != digest:
                raise ValueError(f"fixed embedding model file differs: {name}")
    tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    session = ort.InferenceSession(str(model_dir / "onnx/model_quantized.onnx"),
                                   providers=["CPUExecutionProvider"])

    def embed_vectors(texts, role):
        for start in range(0, len(texts), 16):
            tokens = tokenizer.encode_batch([f"{role}: {text}" for text in texts[start:start + 16]])
            ids = np.array([token.ids for token in tokens], dtype=np.int64)
            mask = np.array([token.attention_mask for token in tokens], dtype=np.int64)
            hidden = session.run(None, {"input_ids": ids, "attention_mask": mask,
                                        "token_type_ids": np.zeros_like(ids)})[0]
            means = (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
            for vector in means / np.linalg.norm(means, axis=1, keepdims=True):
                yield quantize(vector.tolist())

    return embed_vectors


def plain_text(html):
    return " ".join(unescape(TAGS.sub("", html)).split())


def entries(docs):
    """Collect public symbols and their first descriptive paragraphs in document-path order."""
    symbols = {}
    for page in sorted((docs / "library").glob("*.html")):
        for name, html in ENTRY.findall(page.read_text(encoding="utf-8")):
            description = plain_text(html)
            if description:
                symbols.setdefault(name, f"{name}: {description}")
    total = SEARCH_GROUPS * SEARCH_DOCS_PER_GROUP
    if len(symbols) < total:
        raise ValueError("standard library documentation has fewer entries than the fixed shelf needs")
    items = list(symbols.items())
    return [items[i * len(items) // total] for i in range(total)]


def write_vectors(path, meta, titles, vectors):
    mask = (1 << SEARCH_VALUE_BITS) - 1
    lines = [json.dumps(meta, ensure_ascii=False)]
    for title, vector in zip(titles, vectors, strict=True):
        digits = "".join(format(value & mask, "x") for value in vector)
        lines.append(json.dumps([title, digits], ensure_ascii=False, separators=(",", ":")))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=Path, required=True, help="path to CPython Doc/html")
    parser.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args()
    docs = entries(args.docs)
    titles, descriptions = zip(*docs)
    version = plain_text(re.search(r"<title>(.*?)</title>", (args.docs / "library/index.html")
                                   .read_text(encoding="utf-8"), re.S).group(1))
    license_html = (args.docs / "license.html").read_text(encoding="utf-8")
    license_text = re.search(r'<section id="python-software-foundation-license-version-2">.*?<pre>(.*?)</pre>',
                             license_html, re.S).group(1)
    embed = load_embedder(args.model_dir)
    here = Path(__file__).resolve().parent
    write_vectors(here / "corpus.jsonl",
                  {"source": version, "url": DOCS, "license": LICENSE,
                   "license_text": unescape(TAGS.sub("", license_text)).strip(),
                   "changes": "Selected symbol names and first description paragraphs, converted to titles and quantized embeddings.",
                   "embedding": MODEL}, titles, embed(descriptions, "passage"))
    # Dynamic quantization depends on the batch. Run each test query separately, as for live input.
    queries = (next(embed([question], "query")) for question in QUESTIONS)
    write_vectors(here / "queries.jsonl", {"source": "Fixed English queries for this repository", "embedding": MODEL},
                  QUESTIONS, queries)
    print(f"measured: {len(docs)} documents, {len(QUESTIONS)} queries")


if __name__ == "__main__":
    main()
