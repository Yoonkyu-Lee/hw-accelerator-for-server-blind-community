# 손에 드는 기기의 사정

조사일 2026-11-29. 지시문 2번. 표시: **제조사 수치**(제조사가 낸 값), **논문 수치**, **2차 출처**(스펙 사이트, 뉴스, 영상 측정을 옮긴 글), **측정(커뮤니티)**(제3자가 직접 잰 값이나 재현은 못 함), **추정 프로파일**(Qualcomm AI Hub가 낸 예상값, 앱 종단 지연 아님), **어림**(내가 계산). 못 찾은 것은 "못 찾음". 이 노트북에서 돌린 것은 없다.

## 0. 먼저: 이 조사가 줄 수 있는 것과 없는 것

- **태블릿의 지속 전력(발열 한도)을 직접 잰 공개 수치는 못 찾았다.** 폰 수치(5.4~7.3 W)와 수동 냉각 포락선(약 3.5 W)만 확인했다. 태블릿의 예산은 폰보다 크다는 가정에서 어림으로 쓴다(5절).
- **신경망 장치만의 전력**은 Apple, Qualcomm, MediaTek, Samsung 모두 공식으로 내지 않는다. 커뮤니티 측정과 논문 하나만 있다.
- TOPS는 제조사마다 정의(INT8, FP16, 희소성 포함 여부)가 달라 **비교에 쓰지 말 것**. 확인할 수 있는 것은 같은 모형의 추론 시간뿐이다.

## 1. SoC 신경망 장치 공개 수치

| SoC(기기) | 신경망 장치 공개 수치 | 메모리 대역 | 근거와 표시 |
|---|---|---|---|
| Apple M4(iPad Pro) | **38 TOPS** | 약 120 GB/s | TOPS는 [Apple 발표](https://www.apple.com/newsroom/2024/05/apple-introduces-m4-chip/)(제조사 수치). 대역은 스펙 사이트(2차 출처) |
| Apple A17 Pro(iPhone 15 Pro) | **35 TOPS**(제3자 벤치는 격차가 작다는 지적 있음, 18 TOPS 설도 있음) | 약 51.2 GB/s | Apple 발표(제조사 수치), 스펙 사이트(2차 출처) |
| Snapdragon 8 Elite(폰) | **폰용은 TOPS를 공개 안 함**. Gen 5는 이전 대비 NPU 최대 37% 빠르고 효율 16% 향상이라고만 함 | 76.6~85 GB/s(변종별, 불확실) | [Qualcomm 제품 페이지](https://www.qualcomm.com/products/mobile/snapdragon/smartphones/snapdragon-8-series-mobile-platforms/snapdragon-8-elite-gen-5), 스펙 사이트(2차 출처) |
| Snapdragon X Elite / X2 Elite(노트북) | **45 TOPS(INT8) / 80 TOPS(INT8)** | - | Qualcomm 주장(검색 요약만) |
| Samsung Exynos 2500 | **59 TOPS**, 24K MAC NPU(GNPU 2 + SNPU 2) + DSP | - | 삼성 주장(2차 출처) |
| MediaTek Dimensity 9400 | NPU 890. TOPS 수치는 **못 확인**(비공식 글에 50 TOPS) | - | 못 찾음 |
| Google Tensor(G5) | **못 찾음** | - | |
| **Intel Core Ultra 9 185H(이 노트북)** | **NPU(Intel AI Boost) 11 TOPS INT8**(Intel 스펙). CPU·GPU·NPU 합쳐 35 TOPS | - | [Intel](https://www.intel.com/content/www/us/en/products/compare.html?productIds=236849)(제조사 수치). 이론 계산으로는 NCE 타일 2개, 사이클당 INT8 MAC 4,096개, 1.16 GHz에서 **9.5 TOPS**([Chips and Cheese](https://chipsandcheese.com/p/intel-meteor-lakes-npu), 2차 출처) |

- **같은 모형의 추론 시간(Qualcomm AI Hub, 추정 프로파일, [BERT-base](https://huggingface.co/qualcomm/Bert-Base-Uncased-Hf))**: 입력 384토큰. Galaxy S25(Snapdragon 8 Elite) **11.2~12.1 ms(FP16)**, w8a16 양자화 **6.1 ms**. Galaxy S26(8 Elite Gen 5) FP16 **9.0 ms**, w8a16 **4.5~4.6 ms**. 최대 메모리 약 480~550 MB.
  - **어림**: BERT-base 384토큰의 한 번 추론은 약 70 GFLOP(층 안 가중치 8,500만 × 2 × 384 + 어텐션 약 5 GFLOP)이다. 11.2 ms면 **실효 약 6 TFLOPS(FP16)**, w8a16 6.1 ms면 약 11 T(연산/초)다. 폰 NPU가 BERT급에서 이 정도를 낸다.
- **작은 문장 임베딩 모형(Qualcomm MiniLM-v2, 22.7M, 128토큰)**: 8 Elite Gen 5 **0.45 ms**, 8 Gen 1 1.92 ms, QCS6490(IoT, w8a16) 2.48 ms, 차량용 CPU 24.7 ms([HF 페이지](https://huggingface.co/qualcomm/MiniLM-v2), 추정 프로파일, `work/조사/숨긴검색.md`에서 가져옴). 문장당 1 ms 안팎이면 초당 천 문장 규모다(어림).

## 2. 신경망 장치만의 전력과 처리량 (공식은 없고 커뮤니티와 논문)

- **Apple Neural Engine(M4)**: 커뮤니티 측정으로 **FP16 최대 약 19 TFLOPS, 약 6.6 TFLOPS/W, 최대 전력 약 2.8 W**, Apple의 38 TOPS는 연산 세는 방식이 달라 직접 비교가 안 된다([maderix, M4 ANE 2부](https://maderix.substack.com/p/inside-the-m4-apple-neural-engine-615), 측정(커뮤니티), 코드는 공개). 다른 측정(논문, M4 **Pro**): ANE의 GEMM이 **3.8 TFlops에 5.2 W**, 같은 SoC GPU는 4.7 TFlops에 24 W([arXiv 2511.13450](https://arxiv.org/abs/2511.13450), 초록 수준). 두 값이 5배 가까이 어긋난다(칩과 부하가 다름). **신경망 장치의 전력당 처리량이 GPU보다 훨씬 좋다**는 방향은 같다.
- **Intel NPU(Meteor Lake)**: 단독 전력 수치는 **못 찾음**. AnandTech의 UL Procyon(OpenVINO) 측정은 NPU로 돌리면 CPU보다 패키지 전력이 약 10~12 W 낮고 GPU보다 약 3~4 W 낮으면서 성능이 46% 높았다. Digital Trends의 30분 부하에서는 패키지 전력이 GPU 18.9 W, NPU 17.6 W로 차이가 작았다(둘 다 패키지 전체, 2차 출처). 즉 **NPU가 GPU보다 효율적이라는 방향은 맞지만 크기는 부하에 달렸다.**
- **Snapdragon X Elite NPU로 한 기기 안 RAG**: 임베딩 처리량이 CPU 대비 **9.1배**, 시스템 에너지가 **12.3배** 적었다. 질의 120개 전체로는 시스템 에너지 4.0배 적음. 그러나 **시스템 평균 전력은 세 백엔드가 33.24, 32.94, 32.25 W로 거의 같다**. 에너지 이득은 전력이 낮아서가 아니라 **시간이 짧아서** 나온다([arXiv 2606.11257](https://arxiv.org/abs/2606.11257), 논문 수치, 표가 흩어져 짐작해 읽음, 옮겨 적음). 내장 GPU는 CPU보다 1.7배 느리고 에너지는 6.5배(NPU 대비) 많았다. 재순위기(Jina Reranker v2, 278M)는 **OpenCL 백엔드의 배치 채점 결함 때문에 모든 구성에서 NPU에 둠**, 저자는 NPU가 이 부류에서 "유일하게 쓸 만한 온칩 가속기"라고 적는다.
  - **함의**: 에너지를 시스템 전체로 재면 화면과 메모리 같은 고정 전력이 가려서 장치별 전력당 처리량 차이가 안 보인다. 우리 비교는 **장치 경계(NPU만, 칩만)로 맞춰야** 한다는 이전 결정(칩에 유리한 에너지 식을 잡은 일)과 이어진다.
- **정적 그래프 제약**: Intel NPU는 현재 **모든 노드의 shape가 고정된 정적 모형만** 받는다(NITRO 논문, [arXiv 2412.11053](https://arxiv.org/abs/2412.11053), 초록 수준). Qualcomm Hexagon은 QAIRT/QNN **정적 그래프를 미리 컴파일**해야 한다(위 RAG 논문). Apple ANE의 고정 shape 요구는 이번에 **못 확인**. → 재순위처럼 후보 길이가 들쭉날쭉한 일은 **패딩**이나 길이별 그래프가 필요하다(근거 있음. 낭비의 크기는 못 잼).
- **지원 정밀도**: Qualcomm은 FP16과 w8a16(가중치 8비트, 활성 16비트), Intel은 INT8, Apple은 FP16 중심(커뮤니티 측정). 4비트 이하는 NPU 실속도 이득이 어렵다는 서술이 있다(PRISM 논문).

## 3. 태블릿이 오래 버티는 지속 전력

- **폰(2026, Geekerwan 측정을 옮긴 보도)**: iPhone 18 Pro Max의 전력 한도 **5.9 W**, iPhone 17 Pro Max 5.4 W, OnePlus 15 6.1 W, iQOO 15 Ultra **7.3 W(팬 최대)**([Wccftech](https://wccftech.com/iphone-18-pro-max-vapor-chamber-cooling-matches-android-gaming-phones/), 2차 출처). 순간 전력은 15 W 이상이라는 글이 있으나 일화다.
- **수동 냉각 포락선**: 사우샘프턴 논문은 지속 가능한 수동 열 한도를 약 **3.5 W**, 지속 부하의 평균이 7 W를 넘으면 쓰로틀링이 불가피하다고 적는다([논문](https://eprints.soton.ac.uk/439709/1/tus_accepted_paper.pdf), 2018~2020년대 초 폰 기준, 초록 수준).
- **태블릿**: iPad Pro M4는 능동 냉각이 없는 5.1 mm 두께다(Notebookcheck 서술). 한 시간 부하 시험에서 **9분(또는 15분) 뒤 열 상태가 "Nominal"에서 "Serious"로** 바뀌었다(유튜브 시험을 옮긴 글, 두 값이 어긋남, 2차 출처). **지속 와트 실측은 못 찾음.** Notebookcheck의 "M4 40 W TDP"는 칩 일반 스펙이지 iPad의 지속 한도가 아니다.
- **우리가 쓸 예산(어림, 근거가 약함)**: 태블릿 체급 SoC 전체의 지속 전력은 **폰의 5~7 W에서 그 이상 10 W 안팎**으로 가정할 수 있으나 **실측으로 받쳐지지 않았다.** 신경망 장치나 발굴 전용 칩이 쓸 몫은 그중 일부이므로 **수 W 이하**일 것이다(어림). 이것을 합격선에 쓰려면 사용자에게 "가정"이라고 적어 보여야 한다.

## 4. 이 노트북의 Intel NPU가 대리로 타당한가

| 항목 | 이 노트북(185H NPU) | 태블릿급 NPU | 대리로서 |
|---|---|---|---|
| 공개 처리량 | 11 TOPS INT8(이론 9.5) | Apple 35~38, Exynos 59(제조사 주장), 폰 Snapdragon은 비공개 | **3~5배 약하다**(TOPS는 거칠다). 하한으로 쓸 수 있다 |
| BERT급 실측 | 못 잼. 인텔 NPU의 BERT-base 시간은 못 찾음 | 8 Elite 6~11 ms, Gen 5 4.6~9 ms (Qualcomm 추정 프로파일) | 같은 모형을 같은 정밀도로 우리가 재야 보정 가능 |
| 입력 모양 | 정적 shape만 | Qualcomm 정적 그래프, ANE는 미확인 | **비슷한 제약**(정적). 대리로 타당한 쪽 |
| 전력 | 공개 안 됨(패키지 전력만) | 공개 안 됨 | 둘 다 모름. 같은 한계 |
| 메모리 | 노트북 DRAM 공유(대역 못 찾음) | LPDDR5X 51~120 GB/s(2차 출처) | 노트북이 더 넓을 수 있음 |
| 제품 위치 | PC용 첫 세대(Meteor Lake, 2023) | 폰·태블릿 2~3세대 | 낡은 세대. 칩 이득을 **부풀릴** 위험 |

**결론(판단)**: 대리로는 쓸 수 있으나 **하한(약한 쪽)** 이다. 이것으로 얻은 "칩이 NPU보다 N배" 값은 태블릿 NPU에 대해 **과대**일 수 있다. 같은 일을 태블릿급 NPU 수치(Qualcomm AI Hub의 시간 같은 것)로 **한 번 더 보정**한 값을 같이 적어야 한다. 대리라는 것을 숫자 옆에 적는다는 결정 70과 일치한다.

## 5. 작은 교차 인코더를 휴대 기기에서 돌린 수치 (환산 포함)

- **직접 수치**: 못 찾음(MiniLM 교차 인코더를 폰 NPU에서 돌려 쌍당 시간을 보고한 공개 자료). 대신 다음이 있다.
  - Mac Mini(M2) 위 0.6B 교차 인코더, 후보 20개에서 5개 고르기에 **5,754 ms**, 재순위가 전체 지연의 96.3%(PRISM 논문, 논문 수치).
  - Snapdragon X Elite NPU 위 Jina Reranker v2(278M): 표 숫자가 흩어져 정확한 쌍당 시간을 못 읽음(arXiv 2606.11257).
- **환산(어림, 근거를 같이 적음)**: MiniLM 6층 교차 인코더 쌍 하나는 256토큰에 약 6 GFLOP(`깊게읽기.md`). Qualcomm의 BERT-base 384토큰이 8 Elite에서 실효 약 6 TFLOPS(FP16)이면 쌍 하나는 **약 1 ms**, w8a16이면 약 0.5 ms다. 후보 1,000개는 **약 0.5~1초**, 후보 1만 개는 5~10초다. **작은 모형은 NPU 활용도가 낮아 2~4배 느릴 수 있다**(추정). Intel NPU(11 TOPS의 40% 실효 가정)로는 쌍 하나가 약 1.4 ms, 후보 1,000개가 약 1.4초다.
- **이 환산이 뜻하는 것**: 폰 NPU만으로도 후보 1,000개를 **1~3초대**에 읽을 수 있다(어림). 칩이 무언가를 사야 한다면 **더 큰 모형(0.3B~8B)** 이나 **후보 만 개 이상**이다. 0.6B 모형은 쌍당 수십~수백 GFLOP이라 후보 1,000개가 수십 TFLOP, 폰 NPU(실효 수 TFLOPS)로 **수 초~수십 초**다(어림).

## 6. 불리한 것과 못 찾은 것

- **불리한 것 1**: 플래그십 NPU가 이미 BERT-base 384토큰을 5~11 ms에 낸다(추정 프로파일). 소형 교차 인코더 깊이 1,000은 1~3초 안(어림)이라 **"깊게 읽는 데 칩이 필요하다"는 소형 모형 영역에서 약하다.**
- **불리한 것 2**: 에너지 이득이 시간에서 나오고 시스템 전력은 같다는 측정(X Elite RAG). 시스템 전력으로 재면 칩의 전력 이득이 묻힌다. 장치 경계로 맞춰 재야 한다.
- **불리한 것 3**: 우리 대리(Intel NPU)가 약해 상대 이득이 부풀 위험(4절).
- **못 찾음**: 태블릿 지속 와트 실측, 신경망 장치 단독 전력의 제조사 수치, Dimensity와 Tensor의 TOPS, Apple ANE의 정적 shape 요구, 소형 교차 인코더의 폰 실측, 인텔 NPU의 BERT 시간, 이 노트북 DRAM 대역.
