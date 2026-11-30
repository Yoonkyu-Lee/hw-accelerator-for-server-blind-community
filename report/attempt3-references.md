# 참고한 논문과 저장소 (두 번째 시도)

이번 시도에서 실제로 기대거나 견준 것을 한 덩이씩 적는다. 덩이마다 넷: 무엇을 다루는가, 거기서 얻은 생각과 판단(`DECISIONS.md` 번호), 우리에게 불리했던 것, 출처. 숫자 표시는 **논문 수치**(논문에 적힌 값), **제조사 수치**, **2차 출처**(블로그, 뉴스, 스펙 사이트), **초록 수준**(초록이나 요약만 봄), **측정**(이 저장소), **어림**(계산만), **추정**이다. 앞 시도(1차)의 자료는 맨 끝에 한 줄씩만 둔다.

우리 그림: 태블릿 체급의 기기가 받아 둔 글을 이용자의 기준으로 값싼 방식으로 후보를 뽑고, 후보를 깊게 다시 읽어 건진다. 칩은 그 깊게 읽기를 태블릿의 전력 안에서 한다.

---

## A. 깊게 읽기(재순위화)의 값

### BEIR 벤치마크와 교차 인코더
- **다루는 것**: 18개 자료로 검색 방식을 도메인 밖에서 비교하는 벤치마크. 값싼 낱말 검색(BM25), 밀집 벡터, 늦은 상호작용(ColBERT), BM25 상위 100개를 다시 읽는 교차 인코더(MiniLM 6층)를 견줬다.
- **얻은 것**: "깊게 읽기"가 실제로 값을 하는 첫 증거다. 교차 인코더는 평균 BM25보다 약 11% 높고 18개 중 16개에서 이긴다(논문 수치). 쌍을 함께 읽는 것이 일반화에 중요하다는 해석이 우리 첫 관문의 출발이었다(결정 67, 78).
- **불리했던 것**: **ArguAna와 Touché-2020(주장과 반론)에서는 진다.** 우리 첫 시도의 ArguAna 실험이 망가진 까닭과 같은 자료다(결정 66). 교차 인코더가 BM25보다 CPU에서 6.1초, GPU에서 450 ms(DBPedia 100만 건, 후보 100개) 걸려 20 ms의 BM25보다 수백 배 느리다(논문 수치).
- **출처**: [BEIR, arXiv 2104.08663](https://arxiv.org/abs/2104.08663)

### monoT5와 "교차 인코더를 변호함"
- **다루는 것**: 크기가 다른 교차 인코더가 새 도메인에서 얼마나 오르는지. 모형이 클수록 학습에 없던 도메인에서 훨씬 오르고, 이중 인코더를 첫 단계로 써도 BM25보다 나을 게 없다.
- **얻은 것**: "해상도의 축은 모형 크기"라는 판단(결정 72)의 근거. BEIR 8개 자료 평균은 BM25 43.4, 2억 2천만 모형 49.1, 30억 모형 51.4다(RankGPT 논문의 표, 논문 수치).
- **불리했던 것**: 크기를 15배 키워도 2.3점 오른다. 연산은 수십 배다. 우리 칩이 사야 할 것이 모형 크기라면 태블릿의 전력으로 가능한지가 관건이다.
- **출처**: [In Defense of Cross-Encoders, arXiv 2212.06121](https://arxiv.org/abs/2212.06121)(초록 수준), [RankGPT, arXiv 2304.09542](https://arxiv.org/abs/2304.09542)(표 1을 읽음)

### RankGPT, RankZephyr, FIRST (언어 모형으로 목록째 읽기)
- **다루는 것**: 큰 언어 모형이 후보 20개씩 창을 10개 간격으로 밀며 순위를 매기는 방식. gpt-4는 BEIR 8개 자료 평균 53.68로 monoT5 30억(51.36)을 넘는다. FIRST는 순열 전체를 쓰지 않고 첫 토큰만 써서 지연을 50% 줄인다.
- **얻은 것**: 깊이가 올라가는 가장 높은 천장. 질의 하나가 후보 100개에 약 210 TFLOP(7B 모형, 어림)로, 휴대 기기가 못 하는 일의 크기를 가늠하게 했다. 우리는 이것을 칩의 목표로 삼지 않았다(결정 80의 "태블릿의 전력 안").
- **불리했던 것**: 이 점수는 클라우드 gpt-4다. 기기 안 7B가 같은 값을 내는지 이 표는 말하지 않는다. Touché에서는 gpt-4(38.57)도 BM25(44.22)보다 낮다.
- **출처**: [RankGPT](https://arxiv.org/abs/2304.09542), [RankZephyr, arXiv 2312.02724](https://arxiv.org/abs/2312.02724)(초록 수준), [FIRST, arXiv 2406.15657](https://arxiv.org/abs/2406.15657)

### ColBERT와 PLAID (늦은 상호작용)
- **다루는 것**: 질의와 글을 따로 토큰 벡터로 만들고 MaxSim으로 맞추는 방식. 글 쪽을 미리 계산해 두므로 질의 때 계산이 작다.
- **얻은 것**: 글이 이미 기기에 있으니 미리 계산해 두는 길이 맞을 수 있다는 가능성. PLAID는 색인을 한 자릿수 배 줄이고 CPU 지연을 9~45배 줄인다(초록 수준).
- **불리했던 것**: 평균 BM25 대비 +2.5%에 18개 중 9개에서만 이긴다. 색인이 DBPedia 100만 건에 20 GB(BM25는 0.4 GB, 논문 수치)라 태블릿 저장 장치에 부담이다.
- **출처**: [BEIR 표](https://arxiv.org/abs/2104.08663), [PLAID, arXiv 2205.09707](https://arxiv.org/abs/2205.09707)(초록 수준)

### 깊이를 늘리면 꺾인다는 보고들
- **다루는 것**: 후보 수 K를 늘릴 때 품질이 어떻게 변하는가. Elastic은 BEIR로 72.6%가 포화, 20.2%가 정점 뒤 감소, 7.1%가 처음부터 감소라고 센다(90% 규칙: 평균 약 100쌍). Databricks는 K를 늘리면 재현율이 줄고 첫 단계 검색보다 나빠질 수 있다고 한다(유령 적중). DRUID 연구는 6개 재순위기가 주장 검증 자료에서 BM25를 못 이긴다고 한다. 반대로 CheckThat! 2026 하나는 깊이의 영향이 작았다고 적는다.
- **얻은 것**: 이 보고들이 시도 초반에 방향을 바꿨다. "후보 수를 늘리는 것"이 아니라 "얼마나 큰 모형으로 읽는가"가 오르는 축이라고 봤다(결정 71, 72).
- **불리했던 것**: 우리 전제 "연산을 더 쓸수록 더 건진다"의 한 축(후보 수)이 약하다. 강한 밀집 임베딩이 첫 단계일수록 이득이 줄거나 꺾인다.
- **출처**: [Elastic 블로그](https://www.elastic.co/search-labs/blog/elastic-semantic-reranker-part-3)(2차 출처), [Drowning in Documents, arXiv 2411.11767](https://arxiv.org/abs/2411.11767), [Language Model Re-rankers are Fooled by Lexical Similarities, arXiv 2502.17036](https://arxiv.org/abs/2502.17036)(초록 수준)

### PRISM (휴대 기기 재순위의 소프트웨어 해법)
- **다루는 것**: 교차 인코더 재순위를 휴대 기기에서 빠르게 하는 훈련 없는 방법. 후보를 한 묶음으로 올려 층마다 순위가 안정된 후보를 확정하거나 버리고, 층 가중치를 SSD에서 스트리밍한다. 지연 최대 89.2%, 메모리 최대 91.3% 감소(0.6B~8B 모형, Apple M2와 RTX 5070, 논문 수치). 0.6B로 후보 20개에서 5개를 고르는 데 Mac Mini에서 5,754 ms가 걸렸고 재순위가 96.3%였다.
- **얻은 것**: 기기 안 깊게 읽기가 가장 먼저 막히는 곳이라는 근거와, 칩의 차별점 후보(층마다 후보를 줄여 가는 채점기, 결정 73). 이 후보를 우리 모형으로 직접 시험했다.
- **불리했던 것**: **우리 6층 작은 모형으로는 옮겨지지 않았다.** 가운데 곱셈 40% 넘게 아끼면 끝까지 읽은 상위 10건과 6.6건만 겹쳤다(측정, 결정 79). 이득은 더 깊은 모형의 것이었다. 또 PRISM이 지연을 소프트웨어로 이미 줄이므로 칩의 몫이 작아진다. 희소 어텐션 계열 가속기가 짧고 밀집한 재순위 입력에 안 맞는다는 이 논문의 서술도 있다.
- **출처**: [PRISM, arXiv 2510.15620](https://arxiv.org/abs/2510.15620)(EuroSys 2026, 원문을 읽음)

### PreTTR (문서 쪽 미리 계산)
- **다루는 것**: 교차 어텐션이 시작되기 전 하위 층의 문서 표현을 색인 때 미리 계산해 저장하고, 질의 때는 윗층만 계산. 재순위 단계 최대 42배, 저장 압축 95~97.5%(판마다 다름, 초록 수준).
- **얻은 것**: 받아 둔 글에는 "미리 계산해 둘 수 있다"는 길이 열려 있다는 것. 질의 쪽 되풀이는 0.24% 이하라 버렸다(결정 76).
- **불리했던 것**: 모형을 고쳐 다시 학습해야 하고 저장량이 늘며 글이 바뀌면 다시 계산한다. 이번 시도에서 쓰지 않았다.
- **출처**: [PreTTR, arXiv 2004.14255](https://arxiv.org/abs/2004.14255)

## B. 정수로 읽기와 엣지 변환기 칩

### I-BERT (정수만 쓰는 변환기)
- **다루는 것**: BERT의 모든 연산(곱뿐 아니라 GELU, 소프트맥스, 정규화까지)을 정수 근사로 바꿔 부동소수 없이 돌리는 방법. INT8 추론이 T4 GPU에서 FP32보다 2.4~4.0배 빠르고 정확도는 같거나 약간 높다(논문 수치).
- **얻은 것**: 칩의 정답 모델을 "정수만으로" 쓰는 설계의 근거. 소프트맥스와 GELU는 작은 표로, 정규화는 정수 제곱근으로 하는 우리 정답이 이 방식의 길이다(결정 77). 원래 모형과 점수의 순위 상관 0.983, 상위 10건 8.65건 겹침(측정, SciFact).
- **불리했던 것**: 이득은 GPU의 INT8 텐서 코어에서 잰 것이라 우리 칩의 에너지와는 다른 얘기다.
- **출처**: [I-BERT, arXiv 2101.01321](https://arxiv.org/abs/2101.01321)(ICML 2021, 원문을 읽음)

### EdgeBERT, NVIDIA 5 nm 시제품, SpAtten (엣지 변환기 칩)
- **다루는 것**: **EdgeBERT**(MICRO 2021)는 12 nm에서 문장 단위 조기 종료와 전압·주파수 조절로 BERT류 추론을 한다. 1.4 mm², 평균 86 mW, 최적화 없는 추론보다 에너지 7배, Jetson TX2 GPU보다 53배 적다(논문 수치). **NVIDIA 5 nm 시제품**은 4비트로 BERT를 1,711 추론/초/W(0.58 mJ/추론)에 한다(초록). **SpAtten**은 어텐션 토큰과 헤드를 층마다 가지치기한다.
- **얻은 것**: 100 mW 아래 전력대에서 BERT급이 돌 수 있다는 전력 쪽 근거. "같은 공정으로 놓은 에너지로 견준다"는 결정 76의 기준을 어떤 값과 맞춰 볼지 정하는 데 썼다(`견줄숫자.md`).
- **불리했던 것**: 기준선이 낡았다(TITAN Xp, Jetson TX2, Xeon). 오늘의 폰·태블릿 NPU와는 견주지 않았다. EdgeBERT는 문장당 절대 에너지를 우리가 직접 못 읽었다. 5 nm와 4비트는 우리 45 nm 8비트와 같은 판에 올릴 수 없다.
- **출처**: [EdgeBERT, arXiv 2011.14203](https://arxiv.org/abs/2011.14203), [NVIDIA VLSI 2022](https://research.nvidia.com/publication/2022-06_17-956-topsw-deep-learning-inference-accelerator-vector-scaled-4-bit), [SpAtten, arXiv 2012.09852](https://arxiv.org/abs/2012.09852)(초록 수준, 저장소 MIT)

### 공정이 다른 숫자의 환산: DeepScaleTool과 Horowitz
- **다루는 것**: DeepScaleTool은 130 nm~7 nm의 면적, 지연, 에너지 환산 계수를 공개 실리콘 추세로 맞춘 도구다(10→7 nm에서 오차 면적 1.7%, 지연 2.5%, 전력 5%). Horowitz(ISSCC 2014)는 45 nm에서 연산 하나보다 메모리 접근이 훨씬 비싸다는 것을 보였다(캐시 인출 20 pJ, DRAM 약 0.6 nJ/8바이트).
- **얻은 것**: 45 nm 합성을 5 nm 기기와 견줄 때의 주의. 우리 어림(곱하고 더하기 하나 0.3 pJ, 결정 75)의 바탕이다.
- **불리했던 것**: 환산 계수 자체를 못 받았고(45 nm→5 nm), 두 환산식이 130→7 nm 면적에서 7배 어긋난다(논문 서술). Horowitz의 8비트 곱셈 0.2 pJ는 그림 글꼴이 깨져 원문에서 못 읽었다.
- **출처**: [DeepScaleTool, arXiv 2102.10195](https://arxiv.org/abs/2102.10195), [Horowitz ISSCC 2014](https://gwern.net/doc/cs/hardware/2014-horowitz-2.pdf)

## C. 벡터 검색과 저장 장치 가까이의 검색

- **ANNA**(HPCA 2022): 곱 양자화 근사 최근접 검색 가속기. TSMC 40 nm 1 GHz, 가속기 하나 17.51 mm². CPU·GPU 대비 처리량 2.3~61.6배, 에너지 수 자릿수(논문 수치). **NDSearch**(ISCA 2024): SmartSSD 안의 그래프 탐색, CPU의 31.7배(초록). **REIS**(ISCA 2025): SSD 안에서 RAG 검색, 성능 13배와 에너지 55배(초록). **Chameleon**(PVLDB 2024): FPGA 검색과 GPU 언어 모형, 최대 23.72배(초록). **Falcon**, **Proxima**, **IKS**도 읽음.
  - **얻은 것**: 색인 훑기(첫 단계)는 가속기와 저장 장치 가까이 연산이 많이 연구됐다. 우리는 첫 단계가 아니라 **깊게 읽기**를 칩의 일로 정했다(결정 73, 80). 100만 건의 벡터 색인은 수백 MB~수 GB라 태블릿 DRAM에 들어가므로 저장 장치 가까이 계산은 우리 규모에서 이득이 작다(어림).
  - **불리했던 것**: **재순위를 겨눈 전용 칩은 없다.** 없다는 것이 근거가 아니다(수요가 없어서일 수 있다, 결정 73).
  - **출처**: [ANNA 논문](https://yjyjlee.github.io/assets/pdf/hpca22_anna.pdf), [NDSearch, arXiv 2312.03141](https://arxiv.org/abs/2312.03141), [REIS, arXiv 2506.16444](https://arxiv.org/abs/2506.16444), [Chameleon, arXiv 2310.09949](https://arxiv.org/abs/2310.09949), [Falcon, PVLDB 2025](https://www.vldb.org/pvldb/vol18/p3797-jiang.pdf)
- **EdgeRAG**(소프트웨어)와 **DIRC-RAG**(ReRAM 안 계산): 엣지 RAG의 메모리 제약을 푸는 길. 수치는 못 읽었다. 출처: [EdgeRAG, arXiv 2412.21023](https://arxiv.org/abs/2412.21023), [DIRC-RAG, arXiv 2510.25278](https://arxiv.org/abs/2510.25278)

## D. 휴대 기기 신경망 장치의 공개 수치

- **Apple, "Deploying Transformers on the Apple Neural Engine"**: iPhone 13에서 DistilBERT(128토큰, 배치 1)가 3.47 ms에 0.454 W, 9.44 ms에 0.072 W(제조사 수치). 우리가 쓸 수 있는 **유일한 전력 있는 작은 변환기 수치**다. 이것으로 같은 체급 신경망 장치의 에너지 밀도를 0.12~0.28 pJ/MAC로 잡았다(어림, `견줄숫자.md`). **불리했던 것**: 우리 칩 어림(0.67~1.0 pJ/MAC)보다 2.4~8배 낮다. [Apple ML Research](https://machinelearning.apple.com/research/neural-engine-transformers)
- **Qualcomm AI Hub의 BERT-base와 MiniLM-v2 프로파일**: BERT-base 384토큰 11.2 ms(FP16), 6.1 ms(w8a16), 8 Elite Gen 5는 9.0 ms와 4.6 ms. MiniLM-v2(128토큰) 0.45 ms. 모두 시간뿐이고 전력이 없다(추정 프로파일). **얻은 것**: 소형 쌍 하나가 약 1 ms라는 어림(결정 71). **불리했던 것**: 소형 모형 영역에서 칩의 몫이 작다. [HF Bert-Base](https://huggingface.co/qualcomm/Bert-Base-Uncased-Hf), [HF MiniLM-v2](https://huggingface.co/qualcomm/MiniLM-v2)
- **M4 ANE의 커뮤니티 측정과 M4 Pro 논문**: 둘이 9배 어긋난다(0.29 대 2.7 pJ/MAC). **불리했던 것**: 신경망 장치의 에너지를 단정할 근거가 없다. [maderix](https://maderix.substack.com/p/inside-the-m4-apple-neural-engine-615), [arXiv 2511.13450](https://arxiv.org/abs/2511.13450)
- **Snapdragon X Elite NPU 위의 기기 안 RAG**(arXiv 2606.11257): 임베딩, 재순위, LLM 생성을 한 NPU로 돌린 첫 종단 파이프라인. 에너지 이득은 시스템 전력이 아니라 시간 단축에서 나왔다(시스템 평균 33 W로 같음). **얻은 것**: 에너지를 장치 경계로 맞춰 재야 한다는 결정의 근거. [arXiv 2606.11257](https://arxiv.org/abs/2606.11257)
- **Intel NPU(Meteor Lake)**: 11 TOPS INT8(Intel). 한 독립 시험은 같은 정밀도의 GPU보다 거의 4배 느렸다고 적는다. **불리했던 것**: 우리의 대리(결정 70)가 약해 상대 이득이 부풀 위험. [Chips and Cheese](https://chipsandcheese.com/p/intel-meteor-lakes-npu), [AnandTech](https://at-web1.www.anandtech.com/show/21398/asrock-industrial-nuc-box155h-and-asus-nuc-14-pro-review-meteor-lake-ucff-pcs-bring-accelerated-ai/6)(2차 출처)
- **MobileBERT**: Pixel 4(4스레드 CPU)에서 BERT-base 342 ms, MobileBERT 62 ms(128토큰). 범용 프로세서 쪽 공개 실측은 이것뿐이다(2019년). [arXiv 2004.02984](https://arxiv.org/abs/2004.02984)

## E. 같은 목적을 겨누는 것들

- **검색의 AI 요약(Google AI Overviews, AI Mode)**: 질의를 여러 하위 질의로 펼쳐(query fan-out) 종합한다. 하위 질의와 문서 수는 공개 안 됨(2차 출처). 우리와 다른 점은 요약의 깊이를 운영자가 정하고 질의가 서버로 간다는 것. [Search Engine Land](https://searchengineland.com/guide/query-fan-out)
- **AI 서비스의 심층 조사(OpenAI, Perplexity, Gemini)**: 5~30분 걸리고 횟수는 요금제로 묶인다(OpenAI는 출시 때 Plus 월 10회, 지금은 숫자 없이 Limited/Expanded/Maximum). 한도는 자주 바뀌고 2차 출처다. 우리 동기의 "원하는 사람은 많은데 연산이 비싸다"와 맞는 현상. [BGR](https://bgr.com/tech/heres-how-often-you-can-use-deep-research-with-chatgpt-plus), [TechCrunch](https://techcrunch.com/2025/02/15/perplexity-launches-its-own-freemium-deep-research-product/)
- **기기 안 AI(Windows Recall, Apple Intelligence, Gemini Nano)**: 대부분 기기에 이미 있는 자료를 다룬다. Recall은 40 TOPS NPU 요건과 옵트인. 웹이나 커뮤니티 원본을 받아 두고 깊게 파는 기능은 못 찾았다. [Microsoft](https://blogs.windows.com/windowsexperience/2025/10/02/npu-paves-the-way-toward-a-more-intelligent-windows/)
- **탈중앙 커뮤니티의 검색**: Mastodon은 전체 글 검색이 옵트인이고 Elasticsearch가 필요, Lemmy는 로컬 DB 질의에 연합 검색이 없고(오래된 글), Nostr는 릴레이가 해석(NIP-50). "검색이 약하거나 운영자의 색인에 기댄다"는 과제문의 문제가 확인됐다. [fedi.tips](https://fedi.tips/how-do-i-opt-into-or-out-of-full-text-search-on-mastodon/), [NIP-50](https://github.com/nostr-protocol/nips/blob/master/50.md)

## F. 첫 시도에서 넘겨받은 것 (한 줄씩)

- **닫은 `encounter`의 첫 관문**(결정 64~67): SciFact에서만 깊게 읽는 모형이 1.70배였고 ArguAna에서는 가릴 수 없었다. 계기 점검 없이 합격선을 적은 것이 실험을 망가뜨렸다. 이번에 계기부터 점검했다(결정 78).
- **Spiral**([ePrint 2022/368](https://eprint.iacr.org/2022/368)), **SimplePIR**([ePrint 2022/949](https://eprint.iacr.org/2022/949)), **IVE**([arXiv 2512.01574](https://arxiv.org/abs/2512.01574)): 첫 시도의 눈 가린 서재 칩의 기둥이다. 같은 일을 방식에 따라 프로세서가 이미 해내서 칩의 일이 지워졌다(결정 23~25). 이번 주제에서는 쓰지 않았다. 교훈은 "가속하려던 연산이 프로토콜과 이미 있는 장치로 사라질 수 있다"는 것이고, 이번 조사는 그 물음을 매번 던졌다.
