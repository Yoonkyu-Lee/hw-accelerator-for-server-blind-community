# 신원의 뿌리로서의 칩: 익명 증명, 기기 신원, 신뢰 실행 환경, 선행 사례

조사일 2026-11-29. 일 A(`work/지시/조사2-뿌리와-증명.md`). 표시: **논문 수치**, **문서 확인**(공식 문서, 명세, 소스를 읽음), **저장소에서 확인함**, **2차 출처**(뉴스, 요약, 블로그), **검색 요약만**(원문을 못 열고 검색 결과 요약만 봄), **내 논증**(출처 없이 내가 따져 본 것. 추정으로 읽을 것). 못 찾은 것은 "못 찾음". 이 노트북에서 돌린 것은 없다.

## 0. 한눈에 (결론부터)

1. **"칩 한 개 = 신원 하나"는 이미 존재하고 이미 대규모로 쓰인다.** Apple의 Private Access Tokens, Android의 키 증명, TPM 기반 익명 증명이 그것이다. 새 칩이 없어도 폰과 노트북의 보안 칩이 한다.
2. **원격에서 "이 열쇠가 진짜 실리콘 안에 있다"를 믿게 하는 방법은, 이번에 본 모든 사례에서 제조사나 플랫폼 회사의 서명 사슬이었다.** 예외를 못 찾았다. 그러면 제조사가 곧 운영자다. 서버가 없다는 우리 전제와 부딪친다(5.1, 내 논증).
3. **이 길에서 칩 안에서만 되는 일은 "꺼낼 수 없는 열쇠로 서명하기"와 "부팅한 코드의 측정"이다. 둘 다 가속기가 아니라 보안 칩의 일이다.** TPM이 익명 증명 하나를 만드는 데 236 ms(측정, 논문 수치)이고 폰의 소프트웨어는 23 ms다. 하루 글 100개여도 합쳐 24초(어림)다.
4. **"칩 안에서 남의 질의를 몰래 계산한다"는 박스 주인이 공격자인 우리 모델에서 버티지 못한다.** 약 1,000달러 미만의 DDR5 인터포저로 SGX, TDX, SEV-SNP의 증명 열쇠가 뽑혔다(2025). 소프트웨어 공격은 그 앞에서 이미 SGX 열쇠를 뽑았다(Foreshadow, SGAxe).
5. **가속기로 설 수 있는 일은 하나 보였고 약하다.** 열쇠는 보안 칩이 서명만 하고, 그 서명을 영지식으로 증명하는 일이 무겁다(Longfellow: 폰에서 약 1.2초, 논문 수치). 이 무거운 일은 열쇠 경계 밖의 호스트 쪽 일이다. 이것은 일 B의 몫이다. 격자 기반 익명 증명(서명 수백 KB~MB)은 NTT 계열이라 우리 칩과 맞지만 표준도 수요도 없다.

## 1. 익명 원격 증명 (DAA, EPID, 격자 기반)

### 1.1 무엇을 증명하고 무엇을 숨기는가
- **DAA(Direct Anonymous Attestation)**: 발급자가 기기(TPM)에 멤버십 자격증명을 준다. 기기는 "나는 이 그룹의 진짜 기기다"를 서명으로 보이되 어느 기기인지는 숨긴다. 같은 기기의 두 서명을 이을 수 있는지는 **basename**이 정한다. 같은 basename을 쓰면 연결되고(같은 가명), 다르면 연결되지 않는다(논문 수치: [LEPID, WISTP 2019](https://link.springer.com/chapter/10.1007/978-3-030-41702-4_2), 문서 확인: [Intel EPID SDK 문서](https://git-crysp.uwaterloo.ca/miti/linux-sgx-trts-modified/raw/199911ebaf60d068e4641331a06e71462ba8d324/external/epid-sdk-3.0.0/doc/html/Revocation.html)).
- **TPM 2.0 ECDAA**: BN-256 곡선 위의 DAA. 키는 `TPM2_Commit`과 `TPM2_Sign`으로 쓴다. **TCG PC 클라이언트 프로파일 1.05부터 ECDAA, BN_P256, `TPM2_Commit`이 모두 선택 사항이다**([TCG 프로파일 1.06 개정 이력](https://trustedcomputinggroup.org/wp-content/uploads/TCG-PC-Client-Platform-TPM-Profile-for-TPM-2.0-Version-1.06-Revision-32_5April24.pdf), 검색 요약만). 실제 TPM이 지원하는 목록은 못 찾음(한 칩의 예만 봄).
- **Intel EPID**: DAA의 사촌. 그룹 공개키 하나로 어느 멤버의 서명이든 검증하고 발급자도 서명자를 모른다. **basename을 쓰면 연결되고, 안 쓰면 연결되지 않는다.** 폐기가 네 가지(그룹, 개인 키 목록, 서명 목록, 검증자 블랙리스트)다. 서명 목록의 항목이 늘면 모든 멤버의 서명이 느려진다(문서 확인).
- **누가 아는가**: 가입(Join) 때 발급자는 기기의 보증 키(EK)와 그 인증서를 본다. 그래야 "진짜 TPM"임을 확인한다(Scrappy는 `TPM2_ActivateCredential`과 EK 인증서를 쓴다, 논문 확인: [arXiv 2312.00989](https://arxiv.org/abs/2312.00989)). 이후의 서명에서 발급자는 서명자가 누구인지 모르고 검증자도 모른다. **발급자만은 "이 EK 기기가 언제 가입했다"를 안다.**
- **연결 가능성의 조절**: basename을 "커뮤니티 이름"으로 고정하면 그 커뮤니티 안에서는 한 기기가 늘 같은 가명이고(속도 제한이 가능), 다른 커뮤니티와는 연결되지 않는다. 이것이 우리가 "가명은 열쇠"라고 한 구조와 맞는다. 단 같은 basename의 모든 서명이 서로 이어진다는 값을 치른다.

### 1.2 연산과 시간 (실측 수치가 있는 것)
Scrappy(DAA와 TPM으로 속도 제한)의 측정이 가장 직접적이다(논문 수치, [arXiv 2312.00989](https://arxiv.org/abs/2312.00989)). 노트북은 Lenovo ThinkPad A285(Ryzen 5 PRO 2500U), TPM은 ST33TPHF2ESPI, 검증 서버는 AMD EPYC 7513 두 개. 20회 평균이다.

| 기기 | 증명 하나 만드는 시간 | 비고 |
|---|---|---|
| TPM(하드웨어 칩) | **243.16 ms**(그중 암호 연산 236 ms) | |
| 스마트폰(소프트웨어, Pixel 6a) | **26.4 ms**(암호 23 ms) | 열쇠는 TEE가 감싼 파일. 평문 열쇠가 잠깐 메모리에 있음 |
| FIDO 하드웨어 토큰(SoloKey) | 2,771 ms | 80 MHz Cortex-M4 |

- 증명 검증은 서버 한 코어에서 84.1 ms(그중 검증 73.7 ms). 폐기 목록 50개이면 검증 151.4 ms(논문 수치). 서명은 약 660바이트, 종단 지연 0.32초(논문 수치).
- **칩이 더 느리다.** TPM의 236 ms는 폰 소프트웨어의 23 ms보다 10배 느리다. 같은 논문은 TPM이 DAA에 최적화돼 있어 하드웨어 토큰보다는 한 자릿수 빠르다고 설명한다. 요점: 칩의 값어치는 속도가 아니라 **열쇠가 꺼내지지 않는다**는 데 있다(내 논증).
- CACTI(SGX 확장 프로그램으로 속도 증명)는 증명 생성과 검증이 0.25초 안이라고 한다(논문 수치, [arXiv 2007.10397](https://arxiv.org/abs/2007.10397), USENIX Security 2021).
- 격자 기반(양자 대비) DAA/EPID: LEPID 논문은 "플랫폼이 격자 암호용 가속기를 싣게 될 것"을 동기로 쓴다. 서명 크기 비교에서 앞선 해시 기반 EPID는 MB 단위다. 실제 구현 하나(V-LDAA, TPM 2.0 위)는 서명 약 431 kB이고 EC-DAA보다 서명이 37% 빠르다고 한다([ePrint 2024/464](https://eprint.iacr.org/2024/464.pdf), 검색 요약만, 시간 표는 깨져서 못 읽음). 다른 격자 DAA의 서명은 약 2 MB(Surrey 학위 논문, 검색 요약만). **TPM 하드웨어에서 잰 시간은 못 찾음**(모두 CPU 소프트웨어 값).

### 1.3 이 길이 현실에서 어떻게 됐는가 (죽인 쪽)
- **ECDAA는 WebAuthn Level 2에서 빠졌다.** 구현이 없다는 이유로 2020년 4월 이슈가 열리고 5월에 ECDAA 언급을 지웠다([W3C 논의](https://lists.w3.org/Archives/Public/public-webauthn/2020Apr/0143.html), [FIDO 설문 논문](https://arxiv.org/pdf/2107.00577), 검색 요약만).
- **Intel은 EPID 증명 서비스를 2025년 4월 2일 종료했다.** 3세대 Xeon Scalable(Ice Lake Server)부터는 EPID를 아예 지원하지 않고 ECDSA 기반 DCAP만 있다. Intel 지원 문서는 "고객이 Intel에 덜 기대려는 쪽으로 옮겼다"고 설명한다([Intel 지원 문서](https://www.intel.com/content/www/us/en/support/articles/000092568.html), [증명 서비스 페이지](https://www.intel.com/content/www/us/en/developer/tools/software-guard-extensions/attestation-services.html), 검색 요약만). DCAP은 플랫폼마다 인증서가 있어 익명이 아니다. 커뮤니티 글은 "ECDSA 기반은 익명성을 잃는다"고 쓴다(2차 출처). 업계는 익명 증명 대신 **익명이 아닌 증명과 더 큰 통제**를 골랐다.
- **FIDO 보안 키는 익명성을 "같은 증명 키를 10만 개 이상에 넣기"로 얻는다.** 같은 모델 10만 개 이상이 한 증명서를 나눠야 추적이 안 된다는 것이 FIDO 해설이다([FIDO Tech Notes](https://fidoalliance.org/fido-technotes-the-truth-about-attestation/), 검색 요약만, 명세 원문 조항은 못 찾음). 키가 새면 그 모델 전체를 서버마다 폐기하고 장치를 물리적으로 바꿔야 한다. 즉 **익명 집합 = 제조 배치**다. 우리 커뮤니티에는 그런 제조 배치가 없다.
- **상용 TPM의 ECDAA 키 추출**: TPM-FAIL은 Intel fTPM과 STMicro TPM(CC EAL4+ 인증)의 ECDSA 열쇠를 시간 측정만으로 복구했다(Intel 4~20분, STM 4만 번 미만의 관찰 또는 80분). 발표 자료는 ECDAA(BN-256)도 분석 대상에 올렸다([USENIX Sec'20](https://www.usenix.org/conference/usenixsecurity20/presentation/moghimi), [arXiv 1911.05673](https://arxiv.org/abs/1911.05673), 검색 요약만).

## 2. 기기 신원의 뿌리 (PUF, 열쇠 주입, 공개 RTL)

| 방식 | 무엇이 "칩마다 하나, 꺼낼 수 없음"을 만드는가 | 한계 |
|---|---|---|
| Apple Secure Enclave | 칩 제조 중 **Secure Enclave 안의 난수기가 UID를 만들어 퓨즈에 쓴다.** 제조 중에도 밖에서 안 보이고 Apple과 협력사도 모른다. 파생 열쇠는 AES 엔진 안에만 있고 sepOS도 못 본다. JTAG으로도 안 나온다([Apple Platform Security](https://support.apple.com/guide/security/sec59b0b31ff), 문서 확인) | 이 UID를 외부에서 증명하는 인증서는 Apple이 서명한다(4.1). 개발자가 Enclave 안에서 자기 코드를 돌릴 수는 없다(Apple 문서의 설계, 내 읽기) |
| SRAM/링 오실레이터 PUF + 퍼지 추출기 | 제조 편차가 읽을 때마다 거의 같은 비트를 낸다. 잡음은 오류 정정 코드와 보조 데이터로 줄여 열쇠를 낸다 | 보조 데이터가 열쇠 정보를 새게 할 수 있고(편향된 SRAM), 재구성 실패 확률이 10^-6 목표보다 크게 측정된 연구가 있다([arXiv 1907.12144](https://arxiv.org/pdf/1907.12144), 검색 요약만). **강한 PUF(질의-응답을 많이 내주는 것)는 기계학습으로 모형화된다**(아비터, 링 오실레이터 PUF, [Rührmair 외 CCS'10](https://eprint.iacr.org/2010/251), 검색 요약만) |
| OpenTitan(Earl Grey) | 공개 RTL. OTP에 열쇠와 장치 비밀을 넣고 DICE식 신원 사슬을 만든다 | 2023년 첫 테이프아웃, Nuvoton의 별개 칩이 Google 제품에 쓰인다(Google 블로그, 검색 요약만). **공개 RTL이어도 제조 단계에서 누가 비밀을 넣는지는 설계가 못 정한다**(내 논증) |
| Caliptra | 공개 RTL(Apache-2.0), DICE 사슬과 DPE API. "제조 때 UDS를 넣는" 흐름이 명세에 있다(2.0) | 칩 제조사가 UDS를 넣는다. 부팅에서 DICE 사슬 생성이 400 MHz에서 200 ms 안이라는 설명이 있다(2차 출처) |
| Tillitis TKey | 오픈 하드웨어 보안 키. 장치마다 고유한 비밀(UDS)과 실행 앱 측정으로 앱 열쇠를 낸다 | 저장소 라이선스 표기가 API에서 비어 있음. 자세히는 못 읽음 |

공개된 RTL을 직접 확인한 것(저장소에서 확인함): [lowRISC/opentitan](https://github.com/lowRISC/opentitan)(SystemVerilog, Apache-2.0), [chipsalliance/caliptra-rtl](https://github.com/chipsalliance/caliptra-rtl)(SystemVerilog, Apache-2.0), [tillitis/tillitis-key1](https://github.com/tillitis/tillitis-key1)(저장소 언어 표시는 C). 우리 칩과 달리 이들의 일은 열쇠 저장, 해시, 서명, 부팅 측정이다. 큰 수의 연산량이 아니다.

- **제조 편차를 열쇠로 쓰는 일과 "원격에서 그 열쇠가 칩에 있음을 믿게 하는 일"은 별개다.** PUF는 앞쪽만 푼다. 뒤쪽은 4.1과 5.1.

## 3. 신뢰 실행 환경(TEE)과 그 실패

박스를 손에 쥔 주인이 공격자일 때 무엇이 버티는가가 물음이다.

| 시스템 | 실패한 것 | 출처와 표시 |
|---|---|---|
| SGX | **Foreshadow(2018)**: 소프트웨어만으로 Intel 런치와 인용(quoting) 엔클레이브에서 장기 증명 열쇠를 뽑았고, 그 열쇠로 SGX 시뮬레이터가 증명을 위조했다 | [USENIX Sec'18](https://foreshadowattack.eu/foreshadow.pdf), 검색 요약만 |
| SGX | **SGAxe(2020)**: CacheOut으로 Quoting Enclave 봉인 키를 얻고 기기의 EPID 증명 열쇠를 꺼내 임의의 인용에 서명했다. Intel은 "TCB 복구"로 이전의 모든 증명 열쇠를 무효로 한다고 답했다 | [SGAxe 논문](https://sgaxe.com/files/SGAxe.pdf), 검색 요약만 |
| SGX/TDX/SEV-SNP | **TEE.fail(2025)**: DDR5 DIMM에 끼우는 인터포저(1,000달러 미만의 부품이라고 보도)로 메모리 암호문을 읽고, 완전히 갱신된 TDX 기계에서 증명 열쇠를 뽑았다. SEV-SNP의 Ciphertext Hiding을 켜도 된다. NVIDIA GPU 기밀 연산의 증명도 깼다. AMD와 Intel은 물리 공격은 범위 밖이라 답했다. 단 연구진 환경은 DIMM 채널 한 개이고 Intel은 보통 DIMM 여러 개가 필요하다는 단서가 붙는다 | [The Hacker News](https://thehackernews.com/2025/10/new-teefail-side-channel-attack.html), [IEEE S&P'26 포스터](https://www.ieee-security.org/TC/SP2026/downloads/posters/sp2026posters-final75.pdf), 2차 출처와 검색 요약 |
| SGX 소비자용 | Intel은 11, 12세대 Core에서 SGX를 "deprecated"로 표시해 client 플랫폼에서 뺐다 | [Wikipedia 요약](https://en.wikipedia.org/wiki/Software_Guard_Extensions), 2차 출처 |
| Signal 연락처 찾기 | 2017년 SGX 위에 시작. 이후 V12가 연락처 발견 서비스(CDSI)에서 엔클레이브 탈출 취약점 둘을 찾아 노이즈 응답자 개인 키를 꺼냈다고 보고. 고침은 서버 쪽에서 했다 | [Signal 블로그](https://signal.org/blog/private-contact-discovery/), [CyberInsider](https://cyberinsider.com/signal-flaws-allowed-rogue-servers-to-decrypt-users-contact-queries/), 2차 출처 |
| Keystone, Sanctum | 공개 RISC-V TEE. Sanctum 쪽은 하드웨어 공격자를 고려하지 않는다. Keystone은 캐시 같은 공유 마이크로아키텍처 자원을 일반적으로 격리하지 않으며 위협 모형을 배치마다 정한다 | [Keystone, EuroSys'20](https://ar5iv.labs.arxiv.org/html/1907.10119), [Sanctorum](https://arxiv.org/pdf/1812.10605), 검색 요약만 |

**읽는 법**: 소프트웨어 공격자는 마이크로코드 패치로 어느 정도 막혔지만, 증명 열쇠가 한 번 뽑히면 전 세계에서 그 열쇠가 인정받는 동안 위조가 된다. 물리 공격자는 벤더가 범위 밖이라고 선언한다. 우리 모델에서 박스를 쥔 이웃이 바로 그 물리 공격자다(내 논증). **"내주는 집도 속을 못 본다"를 TEE로 하겠다는 길은 닫는다.**(이 프로젝트의 칩은 TEE가 아니라 암호 연산이라 이 실패에 걸리지 않는다. 걸리는 것은 "칩이 신원과 증명의 뿌리"라는 쪽이다.)

## 4. 칩 = 신원인 시스템의 선행

### 4.1 Privacy Pass와 Private Access Tokens (가장 가까운 것, 자세히)
**구조(RFC 9576)**: 네 역할. **Origin**(받는 서비스), **Client**(브라우저나 앱), **Attester**(클라이언트에 대해 무엇을 증명), **Issuer**(토큰을 실제로 발급). 발급자는 클라이언트에 대해 아무것도 모르는 채 증명자를 믿고 서명한다. 토큰은 눈가림(blind) 서명이라 서버가 신원이나 시간에 따른 추적을 못 한다([RFC 9576](https://www.rfc-editor.org/rfc/rfc9576.html), [RFC 9578](https://www.rfc-editor.org/rfc/rfc9578.html), 문서 확인).

**Apple/Cloudflare의 실제 배치**: Apple의 증명자는 **기기의 Secure Enclave에 든 인증서를 확인하고 계정이 정상 상태인지 확인**한 뒤 Cloudflare의 발급자에게 토큰을 요청한다. 발급자는 클라이언트를 모르고 증명자를 믿어 서명한다. Origin은 토큰이 있으면 CAPTCHA를 안 보여 준다. Cloudflare는 Managed Challenge를 쓰는 고객이 65% 넘는다고 적었다. 이 과정에서 웹사이트는 아무 행동도 안 한다([Cloudflare 블로그](https://blog.cloudflare.com/eliminating-captchas-on-iphones-and-macs-using-new-standard/), 문서 확인. [WWDC22 10077](https://developer.apple.com/videos/play/wwdc2022/10077/), 검색 요약만). Apple 개발자 포럼에서 Apple 담당자는 "PAT는 업계 표준이라 Apple 전용 문서가 없다"고 답했다([포럼](https://developer.apple.com/forums/thread/806866), 검색 요약만).

**우리 그림과 겹치는 점과 다른 점**:
- 겹침: 기기 안의 열쇠가 "진짜 기기 하나"를 증명하고, 발급과 사용이 갈려 있어 사이트는 신원을 모른다. 이용자가 체감하는 것은 CAPTCHA가 없어지는 것이다.
- 다름(중요): **증명자가 Apple이다.** 즉 제조사이자 계정 운영자다. 신뢰 목록은 발급자가 정한다("The Issuer gets to decide what Attesters it trusts", [Educated Guesswork](https://educatedguesswork.org/posts/private-access-tokens/), 2차 출처). 증명자가 Apple 기기만 받으므로 Apple이 정한 사람에게만 토큰이 간다.
- 반대 목소리: Google은 비슷한 Web Environment Integrity를 제안했다가 "웹용 DRM"이라는 반발 끝에 2023년 11월 철회했다([The Register](https://www.theregister.com/2023/11/02/google_abandons_web_environment_integrity), 2차 출처). 같은 기사는 Apple의 PAT도 비슷한 우려가 있으나 Safari 점유율이 작아 덜 문제라고 적었다.

**속도 제한(우리 규칙 "한 신원이 정해진 시간에 글 몇 개")에 맞는 표준**:
- **Rate-Limited Tokens**(IETF 초안): 발급자는 출처(origin)를 보고 증명자는 클라이언트 식별을 본다. 분리 모델이다([초안 06](https://www.ietf.org/archive/id/draft-ietf-privacypass-rate-limit-tokens-06.html), 검색 요약만).
- **ARC(Anonymous Rate-Limited Credentials)**: 키 검증형 익명 자격증명. 한 번 발급받은 자격증명을 정해진 횟수(presentation limit)까지 서로 연결되지 않게 보일 수 있다. 한도를 넘으면 연결 불가능성이 깨진다. 한 번 발급이 여러 번 제시를 만든다는 점에서 일회용 토큰보다 확장된다. 영지식 범위 증명을 포함한다. 초안 상태는 자료마다 달라(암호 초안 만료, 프로토콜 초안 01판 2026년 3월) 현재 상태는 못 확정([암호 초안 01](https://datatracker.ietf.org/doc/draft-ietf-privacypass-arc-crypto/01/), 문서 확인).
- **Scrappy**(DAA+TPM): 위 1.2. 한 기기의 신원이 곧 속도 제한의 단위다. **저자들은 기기 안의 열쇠가 뽑혀도 가입을 같은 공개키에서 두 번 못 하게 막아 속도 제한은 유지된다고 주장한다**(논문 확인). 내 읽기: 같은 basename의 복사본들은 같은 가명이라 한도를 나눈다(1.1).

### 4.2 Android의 키 증명 (익명을 발급자와의 거리로 얻는 설계)
- Google은 Android 13부터 **공장에서 개인 키를 넣는 대신, 공개 키만 뽑고 기기가 필요할 때 무선으로 단기 인증서를 받는 Remote Key Provisioning**을 필수로 만들었다. 앱마다 다른 증명 키를 주고 키는 정기적으로 바뀌며(인증서 유효 기간은 대체로 두 달 이내), 키를 검증하는 서버와 증명 키를 발급하는 서버를 분리해 "Google도 증명 키를 특정 기기와 연결할 수 없다"고 한다([Android 블로그, 2022-03](https://android-developers.googleblog.com/2022/03/upgrading-android-attestation-remote.html), 검색 요약만).
- 이 구조도 **발급은 Google이 하고 기기가 알려진 취약 소프트웨어이면 발급을 멈출 수 있다**(같은 글). 유출된 keybox는 폐기되고 팔리는 것의 상당수가 이미 폐기된 사기라는 관찰이 있다([A-SIT keybox 기록](https://a-sit-plus.github.io/warden-supreme/technical/android/leakedkeys), 2차 출처).

### 4.3 사람 단위의 신원: Worldcoin, Idena, 증명서, e-여권
- **Worldcoin Orb**: 홍채로 "한 사람 한 번". Orb 안의 보안 요소가 개인 서명 키를 갖고 제조 때 NVIDIA Jetson과 짝지어진다고 한다([Blockworks](https://www.blockworks.com/news/worldcoin-open-source-orb-code), 2차 출처). 문제: 다른 나라에서 찍은 홍채를 중국 쪽에서 1건 약 30달러에 사들이는 암시장이 보도됐다. 회사는 문제는 홍채가 아니라 팔린 World ID이고 수백 건이라고 답했다(2023, [Gizmodo](https://gizmodo.com/worldcoin-black-market-iris-data-identity-orb-1850454037), [The Block](https://www.theblock.co/post/231433/worldcoin-iris-black-market), 2차 출처). 규제 당국의 의문, 중앙 데이터베이스가 벌집이라는 비판이 따른다([UNSW](https://www.unsw.edu.au/news/2023/08/worldcoin-is-scanning-eyeballs-to-build-a-global-id-and-finance-), 2차 출처). 홍채 코드의 중복 판정 오류율에 대한 독립 평가는 못 찾음.
- **하드웨어 없는 증명**: Idena(주기적 FLIP 시험, 2019 시작, 2022-05에 방향 바꿈), BrightID(소셜 그래프), 가명 파티(Ford, 현장 행사)가 있다([Siddarth 외, arXiv 2008.05300](https://arxiv.org/abs/2008.05300), [Ford 외, arXiv 2011.02412](https://arxiv.org/abs/2011.02412), [Ohlhaver 외, Harvard Ash](https://ash.harvard.edu/wp-content/uploads/2024/06/proof-of-personhood_ohlhaver.pdf), 초록 수준). Siddarth 외는 객관적 자격증명 방식이 "누가 검증자를 검증하나"를 못 푼다고 쓴다.
- **개인 신원 자격증명(Personhood credentials)**: 발급 기관은 정부든 아니든 되고 발급자를 여러 곳에 두며, 생체에 기대지 않아도 된다([Adler 외 2024, arXiv 2408.07892](https://arxiv.org/abs/2408.07892), 초록 수준). 하드웨어 발급자에 대한 논의는 거기서 못 찾음.
- **e-여권 칩 + 영지식**: 여권의 NFC 칩에 정부가 서명한 데이터가 있고, 그 서명을 영지식으로 증명해 "유효한 여권"과 도메인별 고유 식별자를 낸다(ZKPassport, Rarimo). 단점: 칩을 읽을 때 생체 확인이 없어 빌리거나 훔친 여권을 막을 방법이 없다([ethresear.ch 논의](https://ethresear.ch/t/zero-knowledge-proofs-of-identity-using-electronic-passports/19263), [Safe 리서치](https://safefoundation.org/blog/safe-research-zk-passport-where-are-we-now), 2차 출처). 이 경우 **유일성의 뿌리는 이미 지구에 수십억 개 있는 정부 칩이다. 새 칩이 필요 없다.**

### 4.4 "칩은 키만 서명하고 증명은 호스트가" 형태
- 모바일 지갑의 기기 바인딩 키는 ECDSA(P-256)를 서명한다. 그 서명이 담긴 자격증명을 연결 불가능하게 보이려면 서명 검증을 영지식 안에서 증명해야 한다. Google의 **Longfellow-zk**는 ISO mdoc의 ECDSA 자격증명에서 증명 1.17초, 검증 0.68초(Pixel 6 Pro라고 인용되나 **블로그는 같은 문단에서 벤치마크 장비를 Xeon W-2133 워크스테이션이라고도 적어 맞춰 봐야 한다**)이고 Google Wallet에 배치됐다([비교 글](https://eid-privacy.github.io/wp0/2025/11/28/crescent-longfellow-showdown.html), 2차 출처. [저장소](https://github.com/google/longfellow-zk), [Google 블로그](https://blog.google/technology/safety-security/opening-up-zero-knowledge-proof-technology-to-promote-privacy-in-age-assurance/)). Microsoft의 **Crescent**는 mDL 자격증명의 검증 증명을 미리 계산해야 쓸 만하다(1.1 GB, 140초, Xeon W-2133, 같은 글). **이 증명 생성은 키 경계 밖에서 하므로 가속기가 열쇠를 볼 필요가 없다**(내 논증). 이것이 일 B가 이어받을 지점이다.

## 5. 이 길의 구멍 (스스로 찾은 것)

### 5.1 제조사가 곧 운영자다 (구조로 안 막힘)
- **"칩 한 개 = 신원 하나"를 원격에서 믿게 하려면, 열쇠가 실리콘에 있다는 보증이 필요하다.** 이번에 본 모든 사례의 그 보증은 하나의 회사나 기관의 서명 사슬이었다: TPM의 EK 인증서(제조사), Apple UID의 증명(Apple), Android의 증명 키(Google, 폐기도 Google), SGX의 EPID/PCK(Intel), Orb의 서명 키(Tools for Humanity). 예외를 못 찾았다.
- **열린 RTL은 이 구멍을 못 메운다.** 설계를 공개해도 어느 공장이 찍었는지, 칩 하나하나에 비밀이 어떻게 들어갔는지는 설계로 증명되지 않는다. 믿는 제조 공정과 믿지 않는 공정을 나누는 연구(Zebra, "Verifiable ASICs": 믿을 수 없는 공장이 prover를, 믿는 공장이 verifier를 찍음)가 있지만 이는 계산 검증용이고 칩 신원을 대신하지 않는다([Wahby 외, S&P 2016](https://eprint.iacr.org/2015/1243), 검색 요약만).
- **살아 있는 시험**: Intel은 EPID 서비스를 종료했다(1.3). 증명자가 서비스를 끄면 그 위의 모든 칩의 신원이 죽는다. 서버가 없다는 우리 전제와 같은 요구가 반대로 드러난다(내 논증).
- **분산 발급이 가능한가**: 임계 발급(Coconut: 일부 발급자만 모이면 자격증명이 만들어짐, 서명·검증이 수 ms~10 ms, 논문 수치 [arXiv 1802.07344](https://arxiv.org/abs/1802.07344))이 있다. 그러나 발급자가 "이 열쇠는 진짜 칩 안이고 처음 보는 칩이다"를 확인해야 하므로 EK 인증서의 제조사 뿌리와 중복 목록이 필요하다. 서버 없는 커뮤니티에서 누가 그 중복 목록을 갖는지는 문제로 남는다(내 논증, 출처 없음). **분류: 받아들여야 하는 것.** "들어오려면 쓰는 사람 한 명을 알아야 한다"(결정 4)와 같은 종류의 값이다.

### 5.2 칩을 여러 개 사면 신원이 여러 개다 (돈이 곧 발언권)
- 구조로 막히는 부분: 같은 basename 아래에서 한 칩은 한 가명이다. 에뮬레이터는 제조사 증명서가 없어 가입이 거부된다. 한 칩의 열쇠를 여러 대에 복사해도 같은 가명을 만들어 한도를 나눈다(내 논증, 1.1).
- 막히지 않는 부분: **물리 기기를 더 사면 가명이 더 생긴다.** 비용의 감: 진짜 기기를 시간당 빌려 주는 서비스가 있다. 클라우드 안드로이드 폰 임대가 시간당 0.10~0.50달러라는 보고가 있고(Group-IB 2026-03, [Malwarebytes](https://www.malwarebytes.com/blog/news/2026/03/criminals-are-renting-virtual-phones-to-bypass-bank-security), 2차 출처), 진짜 기기라 Play Integrity나 App Attest를 통과한다. 물리 팜 장비가 1대 600~1,600달러라는 수치는 단일 2차 출처다([Adex](https://adex.com/blog/?p=5750), 검증 못 함). 어림: 하루 한도가 N개인 신원 하나를 임대하면 글 한 개당 약 (2.4~12달러)/N이다. N=10이면 0.24~1.2달러다(내 계산, 임대 일 단위 어림). **분류: 받아들여야 하는 것.** 가명의 값이 이 가격보다 크면 뚫린다.
- **분류**: 칩 가격 자체의 공개 시세는 못 찾음. 따라서 "칩을 사서 신원을 만드는 비용"의 직접 수치는 없다.

### 5.3 칩을 훔치거나 빌리거나 팔면
- 구조로 안 막힌다. e-여권 쪽 논의가 같은 점을 지적한다(생체 확인 없음). 기기 자격증명은 기기를 가진 사람의 것이다. Worldcoin에서는 실제로 신원을 파는 시장이 생겼다(5.2 출처).

### 5.4 칩을 사는 순간이 현실 신원으로 이어지는가
- DAA의 가입에서 **발급자는 EK를 본다**(1.1). 이후의 서명은 익명이다. 그러므로 이어질 수 있는 곳은 "가입 시점의 발급자"와 "구매 기록(판매자, 배송, 결제)"을 합친 쪽이다. 공개 자료에서 판매자가 EK나 일련번호를 기록한다는 증거는 못 찾음. Apple은 UID를 자기도 모르게 설계했다고 적는다(2절). 우리 설계에서 발급자와 판매자가 같은 곳이면 이 연결이 가능하다(내 논증).
- **분류**: 발급자를 제조사와 분리하고 현금 구매를 쓰면 줄일 수 있으나, 칩에 인쇄된 일련번호와 EK의 대응이 제조사에 있는지는 확인 못 함. 받아들이거나 따로 확인해야 한다.

### 5.5 에뮬레이터로 속일 수 있는가
- 제조사 인증서가 있는 열쇠가 없으면 가입이 안 된다. 그러나 **인증서가 있는 열쇠가 한 번 새면** 에뮬레이터가 그 열쇠로 서명한다: SGAxe, Foreshadow(1.3, 3절), Android keybox 유출(4.2), TPM-FAIL(1.3). 막는 장치는 폐기이고 폐기는 발급자의 몫이다(5.1). EPID의 서명 폐기 목록이 늘면 모든 멤버의 서명이 느려지고(문서 확인), Scrappy의 검증은 폐기 50개에서 2배 느려진다(1.2). **분류: 구조로 막히는 것이 아니라 폐기 운영으로 줄이는 것**이다.
- 부분적으로 막히는 것: 같은 basename을 쓰면 새어 나온 열쇠 하나가 만드는 신원은 한 개다(5.2). 물리 열쇠 N개를 뽑아야 N개의 신원이다.

### 5.6 구멍 표

| 구멍 | 분류 | 까닭 |
|---|---|---|
| 에뮬레이터가 신원을 만듦 | **구조로 막힘**(제조사 증명서 없으면 가입 불가) | 5.5. 단 증명서가 새면 폐기에 의존 |
| 한 칩이 여러 신원 | **구조로 막힘**(같은 basename이면 한 가명) | 1.1 |
| 칩 하나로 다른 커뮤니티와 연결 | **구조로 막힘**(basename이 다르면 연결 안 됨) | 1.1 |
| 제조사나 발급자가 운영자가 됨 | **받아들여야 함**(또는 우리 전제가 깨짐) | 5.1. 서버 없음 전제와 충돌 |
| 칩을 여러 개 사면 신원 여러 개 | **받아들여야 함** | 5.2 |
| 훔치기, 빌리기, 팔기 | **받아들여야 함** | 5.3 |
| 구매 시점과 가입 시점의 연결 | **확인 못 함, 받아들일 수 있음** | 5.4 |
| 열쇠 추출(물리, 부채널) | **줄일 수 있을 뿐** | 3절. 폐기와 비용 |
| 폐기 목록을 쥔 쪽이 권력자 | **받아들여야 함** | 5.1, 5.5 |

## 6. 결론: 칩 안에서만 할 수 있는 일, 그리고 가속기인가

**프로토콜로 대체되지 않는 일(칩 안에서만 되는 일)의 목록**:

| 일 | 칩 안에서만 되는 까닭 | 보안 칩인가 가속기인가 | 연산 규모 |
|---|---|---|---|
| (1) 꺼낼 수 없는 기기 열쇠 | 소프트웨어는 열쇠 복사를 못 막는다. 퓨즈, OTP, 가려진 AES 엔진 | **보안 칩** | 열쇠 저장과 서명. 작다 |
| (2) 그 열쇠로 하는 익명 서명(ECDAA) | 열쇠가 칩 밖에 나오면 복사됨 | **보안 칩** | 증명 하나 TPM 236 ms, 소프트웨어 23 ms(논문 수치). 하루 글 100개면 약 24초(어림). **가속 필요 없음** |
| (3) 부팅 코드의 측정과 DICE 신원 사슬 | 첫 코드가 변조되면 뒤 사슬이 무의미 | **보안 칩** | 200 ms 안(Caliptra 2차 출처) |
| (4) 칩 안에서 남의 질의를 몰래 계산(TEE) | 주인에게서 계산을 가려야 함 | 가속기가 아니라 TEE | **물리 공격자 앞에서 실패**(3절). 우리 모델에서 서지 않음 |
| (5) 증명 생성(영지식)을 칩 안에서 | 열쇠가 칩 안에 있어야 한다는 가정 | **칩 안에서 할 이유가 없음** | 열쇠를 안 쓰고 서명만 입력이면 호스트에서 가능(4.4). 약 1.2초(Longfellow, 논문 수치) |
| (6) 격자 기반(양자 대비) 익명 증명 | 위와 같음 | **연산이 무거운 유일한 후보**(NTT 계열) | 서명 431 kB~MB(검색 요약만). **표준 없음, 수요 없음**(ECDAA조차 WebAuthn에서 제거) |

**수업은 ML 하드웨어이므로 정직하게 쓴다**: (1)~(3)은 **그냥 보안 칩**이다. 가속기가 아니다. 이번에 본 어떤 보안 칩도 큰 수의 모듈러 연산이 병목이라고 하지 않았다. 병목은 열쇠가 칩에서 안 나가는 것과 제조사 신뢰 사슬이다. (4)는 우리 위협 모형에서 서지 않는다. (5)가 "가+나" 결합의 가장 정직한 모양인데 거기서 가속이 필요한 부분은 열쇠 경계 밖이고(일 B), 칩이 신원의 뿌리가 된다는 가설과 따로 놀 수 있다. (6)만 우리 칩의 연산(NTT)과 맞지만 그 위에 서는 제품이 없다.

**지휘에게 한 줄**: "칩이 신원의 뿌리"는 **보안 칩 + 제조사 서명**으로 이미 존재하고 이미 쓰이며, 가속기가 필요한 부분은 그 뿌리가 아니라 그 위에서 증명을 만드는 호스트 쪽 일이다. 두 가설을 한 칩에 묶을 이유는 이번 조사에서 못 찾았다.

## 7. 우리 주장에 불리한 발견 모음 (순서 없이)

1. **새 칩이 필요 없다**: Apple PAT, Android 키 증명, TPM이 같은 일을 이미 하고 있다(4.1, 4.2).
2. **업계가 익명 증명에서 물러났다**: ECDAA는 WebAuthn에서 제거됐고(2020), Intel EPID 서비스는 종료됐고(2025), 대체인 DCAP은 익명이 아니다(1.3).
3. **칩이 소프트웨어보다 느리다**: 증명 하나가 TPM 236 ms, 폰 소프트웨어 23 ms(1.2).
4. **익명 집합이 제조 배치다**: FIDO는 익명을 10만 개 이상의 같은 증명 키로 얻는다. 키가 새면 모델 전체를 폐기해야 한다(1.3).
5. **제조사 뿌리 없이 칩 신원을 믿게 할 방법을 못 찾았다**(5.1). 열린 RTL은 그것을 풀지 않는다.
6. **TEE는 물리 공격자 앞에서 실패한다**(3절). 우리 박스 주인은 물리 공격자다.
7. **신원은 돈으로 산다**: 진짜 기기의 시간 임대가 시간당 0.10~0.50달러(2차 출처)(5.2).
8. **유일성의 뿌리는 칩이 아니어도 된다**: e-여권(수십억 개), Idena, BrightID, 가명 파티(4.3).
9. **하드웨어 증명을 웹에 넣으려던 시도가 반발로 철회됐다**: WEI(2023)(4.1).
10. **격자 기반 익명 증명의 서명이 크다**(431 kB~MB). 회선이 느린 곳이 전제인 우리에게 불리하다(1.2).

## 8. 못 찾은 것, 확인하지 못한 것

- TPM이나 보안 칩의 시장 가격과 "한 개당 신원 값"의 직접 수치.
- 어느 상용 TPM이 `TPM2_Commit`과 BN-256을 지원하는지의 목록(선택 사항이라는 것까지만 확인).
- TPM 하드웨어에서 잰 **격자 기반** DAA 서명 시간(모두 CPU 소프트웨어).
- Apple PAT의 증명자 정책 원문(Apple 포럼은 문서가 없다고 답함. WWDC22 영상은 검색 요약만).
- FIDO 10만 개 규정의 명세 조항 원문(해설과 논문 인용만).
- Microsoft Pluton, Android StrongBox의 열쇠 주입 설계(검색에서 나오지 않음).
- Longfellow가 보이는 서명의 열쇠가 보안 요소 안에 있는가(저장소 문서를 못 읽음). 1.17초가 폰 값인지 워크스테이션 값인지(출처 둘이 어긋남).
- Orb의 서명된 홍채 이미지의 재생이나 위조 가능성, 홍채 코드 중복 판정의 독립 평가.
- 판매자나 제조사가 EK나 일련번호를 구매 기록과 묶어 보관하는지(5.4).
- ePrint(2024/864 등)는 자동 요청을 막아 원문을 못 열었다. 격자 DAA의 정확한 시간 표는 못 봄.
- Signal CDSI 사건(V12)의 공개 날짜와 Signal이 지금 SGX를 어디에 쓰는지.
