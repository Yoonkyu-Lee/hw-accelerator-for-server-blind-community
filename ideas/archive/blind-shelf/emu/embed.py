"""Build shelf and query vectors with the fixed sentence model. This is the only file in this idea branch with external Python dependencies.

Source: CPython standard library documentation, Python Software Foundation License v2.
Embeddings use Xenova's ONNX conversion of intfloat/multilingual-e5-small (MIT).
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
    "쉼표로 나눈 표를 읽고 각 행을 열 이름으로 접근하려면?",
    "압축 파일 안에 있는 여러 파일의 이름을 확인하고 싶다.",
    "시간대가 있는 시각을 다른 나라의 현지 시각으로 바꾸려면?",
    "인접한 항목을 공통 키에 따라 차례대로 묶고 싶다.",
    "정규 표현식에서 이름 붙인 부분의 일치 결과를 어떻게 얻나요?",
    "여러 스레드가 생산한 일을 소비자가 안전하게 받으려면?",
    "웹 주소의 질의 문자열을 키와 값으로 분해하고 싶다.",
    "키가 없을 때 기본값이 자동으로 들어가는 사전이 필요하다.",
    "여러 경로에서 파일 이름 패턴이 같은 항목을 재귀적으로 찾으려면?",
    "직렬화된 객체를 바이트에서 다시 복원하려면?",
    "테스트에서 의도한 예외가 발생했는지 확인하는 방법은?",
    "명령줄에서 값을 여러 번 받는 옵션을 정의하려면?",
    "소켓에서 상대 주소와 함께 데이터그램을 받으려면?",
    "임시 디렉터리를 만들고 사용한 뒤 자동으로 정리하고 싶다.",
    "이벤트 루프에서 여러 코루틴의 완료를 함께 기다리고 싶다.",
    "실패한 실행의 스택을 문자열로 남기려면?",
    "두 문자열이 얼마나 비슷한지 계산하고 싶다.",
    "암호학적으로 안전한 난수로 URL에 쓸 토큰을 만들려면?",
    "날짜 문자열을 형식에 맞춰 읽고 싶다.",
    "여러 값을 넣고 가장 작은 값을 먼저 꺼내는 자료구조는?",
    "파일의 수정 날짜와 권한을 어떻게 읽나요?",
    "분수로 정확히 계산하고 기약분수를 얻는 방법은?",
    "다른 프로그램을 실행하고 표준 출력만 읽으려면?",
    "SQL에 이름을 붙인 매개변수를 전달하는 방법은?",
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
                   "changes": "기호 이름과 첫 설명 문단을 골라 제목과 양자화 임베딩으로 변환.",
                   "embedding": MODEL}, titles, embed(descriptions, "passage"))
    # Dynamic quantization depends on the batch. Run each test query separately, as for live input.
    queries = (next(embed([question], "query")) for question in QUESTIONS)
    write_vectors(here / "queries.jsonl", {"source": "이 저장소의 고정 한국어 질의", "embedding": MODEL},
                  QUESTIONS, queries)
    print(f"measured: {len(docs)} documents, {len(QUESTIONS)} queries")


if __name__ == "__main__":
    main()
