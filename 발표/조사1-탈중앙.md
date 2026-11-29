# 탈중앙 커뮤니티와 익명 통신 조사: "칩이 메우는 구멍"이 정말 있는가

조사일 2026-11-28. 25분 견적 조사다. 표시는 셋이다. **문서 확인**(공식 문서, 명세, 저장소를 직접 읽음), **논문 수치**(논문이나 저자 페이지에 적힌 값), **추정**(구조로 미루어 본 것이거나 2차 출처). 출처를 찾지 못한 칸은 "못 찾음"이라 쓴다.

## 1. 비교표

열: (A) 누가 내 IP나 신원을 보나 / (B) 무엇을 읽었는지 누가 아나 / (C) 검색은 누가 하나 / (D) 운영자나 중계자 / (E) 알려진 구멍 한 줄

| 체계 | (A) IP·신원 | (B) 읽은 것 | (C) 검색 | (D) 운영자·중계자 | (E) 알려진 구멍 |
|---|---|---|---|---|---|
| Nostr | 접속한 릴레이 전부. 클라이언트가 릴레이마다 websocket을 직접 연다 ([NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md), 문서 확인). IP가 보인다는 것은 연결 구조에서 나온 추정 | 릴레이. `REQ` 필터에 `authors`, `ids`, `kinds`를 그대로 보낸다 ([NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md), 문서 확인) | 릴레이가 한다. `search` 필드를 릴레이가 해석한다 ([NIP-50](https://github.com/nostr-protocol/nips/blob/master/50.md), 문서 확인) | 릴레이 운영자. NIP-01은 기록 금지를 말하지 않는다 (문서 확인) | 릴레이가 IP, 구독 필터, 검색어를 함께 본다 (추정) |
| Aether | 연결한 피어. 글에는 IP가 붙지 않고 "누가 처음 올렸는지 아무도 모른다"고 한다 ([FAQ](https://getaether.net/docs/faq/how_private_is_aether/), 문서 확인) | 못 찾음 | 못 찾음 | 중앙 서버 없음 (2차 출처, [The New Stack](https://thenewstack.io/aether-a-decentralized-reddit-with-self-moderation-and-privacy/), 추정) | 더미 노드를 많이 띄운 공격자가 시간이 지나면 처음 올린 노드를 좁혀 "집 앞까지" 온다고 스스로 적음. Tor는 설정 파일로만 켠다 ([FAQ](https://getaether.net/docs/faq/how_private_is_aether/), 문서 확인) |
| Bitsocial(Plebbit) | 같은 pubsub 주제의 피어. 저자 말로 "읽는 사람에게 익명이 아니다" ([백서 토론](https://github.com/plebbit/whitepaper/discussions/2), 문서 확인) | IPFS로 받으므로 DHT와 Bitswap을 보는 피어 (아래 IPFS 줄, 추정) | 백서에 없음 (문서 확인) | 서브플레빗 주인 노드가 상시 켜져 captcha와 결과에 서명한다. 댓글은 주인이 관리자와 같은 힘을 가진다고 지적 ([백서 토론](https://github.com/plebbit/whitepaper/discussions/2), 문서 확인) | 위험한 이용자에게 VPN이나 Tor를 권할 뿐 익명층이 없다 (같은 출처, 문서 확인) |
| Manyverse / SSB | 직접 연결한 피어, pub, LAN 방송을 듣는 모두. room은 내용은 못 보지만 주소를 보는지는 안내서에 없음 ([프로토콜 안내서](https://ssbc.github.io/scuttlebutt-protocol-guide/), 문서 확인) | 사실상 없음. 팔로 그래프 2~3홉의 피드를 통째로 복제해 로컬에서 읽는다 (같은 출처, 문서 확인) | 안내서에 없음. 복제한 피드를 로컬에서 찾는다고 보는 것은 추정 | pub, room (같은 출처, 문서 확인) | 피드 내용과 팔로 관계가 공개다. 비밀 메시지도 보낸 이, 시각, 크기가 보인다 (같은 출처, 문서 확인) |
| Warpnet | 직접 연결한 libp2p 피어와, NAT 뒤라면 회로 중계 노드(기본 목록은 프로젝트가 돌리는 셋) ([구조 문서](https://warp-net.github.io/docs/architecture.html), 문서 확인) | 글쓴이 노드. 프로필을 열면 글쓴이 노드에 직접 묻고, 미디어도 글쓴이 노드에서 받는다 (같은 출처, 문서 확인) | 구조 문서에 없음 (문서 확인) | 부트스트랩 겸 중계 노드, 신고에 투표하는 중재 노드, Fediverse·Nostr 다리 (같은 출처, 문서 확인) | Tor나 익명성 언급이 없다. 읽는 사람이 글쓴이 노드에 직접 붙는다 (같은 출처, 문서 확인) |
| Lemmy | 인스턴스 운영자 (공식 문서 못 찾음, 서버 구조에서 추정) | 인스턴스 운영자 (추정) | 인스턴스 (추정) | 인스턴스 운영자 | 못 찾음 |
| Mastodon(ActivityPub) | 인스턴스 운영자. 기본 개인정보 방침이 로그인 IP와 브라우저를 기록한다고 적는다 ([방침 엔티티 문서](https://docs.joinmastodon.org/entities/PrivacyPolicy/), [PoPETs 2024 사례 연구](https://petsymposium.org/popets/2024/popets-2024-0138.php): 351개 방침 대부분이 기본값, 논문 수치) | 인스턴스 운영자 (추정) | 인스턴스 (추정) | 인스턴스 운영자. 방침은 인스턴스마다 다르다 | 운영자가 IP를 차단 회피 판정에 쓴다고 방침에 적힘 (위 출처, 2차 출처 포함 추정) |
| Tor 숨은 서비스 | 아무도 못 본다고 설계. 연결 전체가 대개 중계 6개(클라이언트 셋, 서비스 셋) ([Tor 개요](https://community.torproject.org/onion-services/overview/), 문서 확인) | 서비스 운영자는 무엇을 요청했는지 안다. 다만 누가 요청했는지 모른다 (구조상 추정) | 없음. 제3자 검색 엔진에 맡긴다 (추정) | 자원봉사 중계자 | 개요 문서가 한계를 적지 않는다. 저지연 혼합 없는 경로이므로 양 끝 관측 상관 공격이 남는다 (Session 백서가 같은 성질을 적음, 아래 줄. Tor 쪽 원문은 이번에 안 읽음) |
| BitTorrent + DHT | 같은 토렌트의 모든 피어와 DHT 노드. `announce_peer`가 infohash, IP, 포트를 남긴다 ([BEP 5](https://www.bittorrent.org/beps/bep_0005.html), 문서 확인) | DHT 노드와 피어가 infohash를 본다 (같은 출처, 문서 확인) | 바깥 색인 사이트. DHT는 infohash로 피어만 찾는다 (같은 출처와 [Le Blond 외 LEET'10](https://static.usenix.org/events/leet10/tech/full_papers/LeBlond.pdf), 추정) | 트래커, 색인 사이트 | 노트북 한 대로 103일 동안 1억 4,800만 IP, 20억 다운로드를 모았다 ([Le Blond 외](https://arxiv.org/abs/1004.0930), 논문 수치) |
| Freenet / Hyphanet | darknet 모드는 친구만 직접 본다. "친구의 친구의 친구"를 거쳐 나머지에 닿는다 ([소개](https://www.hyphanet.org/pages/about.html), 문서 확인) | 경로 위 노드가 요청을 전달하지만 누가 처음 요청했는지 가리기 어렵다고 주장 (같은 출처, 문서 확인) | 소개에 없음 (문서 확인) | 없음. 모두 저장소와 대역을 낸다 (같은 출처, 문서 확인) | 통계로 다운로더를 짚는 수사 기법([Levine 외 2017](https://people.cs.umass.edu/~liberato/home/publication/statistical-detection-of-downloaders-in-freenet), 논문 수치는 거짓 양성 0.002 ± 0.003이고 [Hyphanet이 반박](https://www.hyphanet.org/the-discredited-levine-2017-approach-is-still-used.html)함). path folding을 쓴 별도 공격도 있다(2차 출처, 추정) |
| Session(Oxen) | 첫 홉 서비스 노드만 클라이언트 IP를 본다. 무작위 3홉 onion request ([백서 arXiv 2002.04609](https://arxiv.org/abs/2002.04609), 논문 확인) | 메시지를 맡는 swarm이 받는 계정을 안다 (추정) | 해당 없음(메신저) | 담보를 건 서비스 노드 운영자 (같은 출처) | 첫 홉과 마지막 홉을 함께 보는 전역 수동 공격자는 IP와 상대를 이을 수 있다고 백서가 스스로 적음 (같은 출처, 논문 확인) |
| SimpleX | 받는 쪽 라우터는 Tor 없이 직접 붙은 수신자의 IP를 본다. 보내는 쪽 IP는 2홉 비공개 라우팅으로 가린다 ([simplexmq 개요](https://github.com/simplex-chat/simplexmq/blob/stable/protocol/overview-tjr.md), 문서 확인) | 라우터가 같은 연결로 어느 큐에 접근하는지 본다. Tor를 써도 마찬가지다 (같은 출처, 문서 확인) | 해당 없음 | 누구나 띄우는 라우터 | 신원을 아는 특정 이용자를 겨냥한 공격은 막지 않는다고 스스로 적음 (같은 출처, 문서 확인) |
| Briar | 연락처와 Tor. 기기끼리 직접 동기화하고, 온라인이면 Tor, 오프라인이면 블루투스와 Wi-Fi를 쓴다 ([작동 방식](https://briarproject.org/how-it-works/), 문서 확인) | 연락처만 (추정) | 못 찾음 | 서버 없음. 시간이 엇갈리는 이용자에게는 Briar Mailbox (같은 출처, 문서 확인) | 위협 모형이 장거리 통신망을 적이 다 본다고 가정한다. 기기를 지키지 못하는 이용자는 적으로 본다 (같은 출처, 문서 확인) |
| IPFS | 누구나. PeerID로 DHT를 찾으면 집 IP가 드러날 수 있다고 공식 문서가 적음 ([개인정보와 암호화](https://docs.ipfs.tech/concepts/privacy-and-encryption/), 문서 확인) | 누구나. 누가 어떤 CID를 받거나 다시 내주는지가 공개되고 DHT 질의를 엿볼 수 있다 (같은 출처, 문서 확인). Bitswap 요청 방송을 수동으로 모아 게이트웨이의 숨은 노드 ID까지 찾았다 ([Balduf 외 ICDCS 2022](https://arxiv.org/abs/2104.09202), 논문 확인) | CID로만 찾는다 (추정) | 게이트웨이 (같은 출처) | 요청 방송에 기대는 구조 전체가 감시에 열려 있다고 저자가 일반화한다 ([Balduf 외](https://arxiv.org/abs/2104.09202), 논문 확인) |
| Cwtch (덧붙임) | Tor v3 onion 서비스 위. 프로필은 ed25519 열쇠다 ([보안 안내서](https://docs.openprivacy.ca/cwtch-security-handbook/print.html), 문서 확인) | 믿지 않는 서버는 그룹 인원과 내용을 모른다고 주장 (같은 출처) | 못 찾음 | 믿지 않는 중계 서버 (같은 출처) | 그룹 통신은 "아직 연구 중"이라고 스스로 적음 (같은 출처, 문서 확인) |
| OneSwarm (덧붙임) | 친구만 (친구 간 P2P) ([Isdal 외 SIGCOMM 2010](https://homes.cs.washington.edu/~arvind/papers/oneswarm.pdf)) | 질의를 전달하는 친구들. 다만 처음 요청한 이인지 전달자인지 가리기 어렵게 만든다 (추정) | 친구망 위로 퍼지는 질의 (같은 출처, 추정) | 없음 | 공격자가 피어의 15%이면 남은 피어의 90% 넘게 공격자 둘에 붙어 출처가 드러난다 ([CCS 2011](https://www.freehaven.net/anonbib/cache/ccs2011-oneswarm.pdf), 논문 수치) |

## 2. 하드웨어 없이는 못 메우는 구멍이 무엇인가

후보 구멍을 하나씩 본다. 결론부터 말하면 칩 없이는 못 메운다고 분명히 말할 수 있는 구멍은 이번 조사에서 찾지 못했다. 칩이 바꾸는 것은 가능 여부가 아니라 집 박스의 비용(시간, 전력)이고, 그 이득도 메모리 대역폭이 위를 막는다.

### 2.1 낯선 사람이 내 IP를 본다
- (a) 메운 사례가 있다. Tor 숨은 서비스(중계 6개), Session(3홉), Briar와 Cwtch(Tor 위), Freenet darknet 모드(친구만 직접 연결). 모두 소프트웨어다 (위 표의 출처, 문서 확인).
- (b) 부족한 점은 저지연 경로의 양 끝 상관 공격이다. Session 백서가 이를 저지연 설계의 성질로 받아들인다 ([arXiv 2002.04609](https://arxiv.org/abs/2002.04609), 논문 확인). 친구 간 망에서는 친구가 공모하는 공격이 있다(OneSwarm 15%에서 90%, [CCS 2011](https://www.freehaven.net/anonbib/cache/ccs2011-oneswarm.pdf), 논문 수치).
- (c) 칩은 이 구멍과 관계가 없다. 우리 구조에서 이것을 막는 것은 "아는 사람하고만 직접 잇기"라는 배치이고, 이는 Freenet darknet, OneSwarm, Briar와 같은 생각이다. **하드웨어 없이 못 메운다고 볼 수 없다.**

### 2.2 내주는 집이 내가 무엇을 받아 갔는지 안다 (PIR)
- (a) 메운 사례가 있다. 소프트웨어 단일 서버 PIR이 이미 메모리 대역폭 가까이 돈다.
  - SimplePIR: 1 GB 데이터베이스에서 코어당 10 GB/s, 기계 메모리 대역폭의 81%. 오프라인 힌트 121 MB, 질의당 온라인 통신 242 KB ([eprint 2022/949](https://eprint.iacr.org/2022/949), [USENIX Security 2023](https://www.usenix.org/conference/usenixsecurity23/presentation/henzinger), 논문 수치). DoublePIR은 7.4 GB/s/코어에 힌트 16 MB (같은 출처, 논문 수치).
  - YPIR: 32 GB 데이터베이스에서 힌트 없이 12.1 GB/s/코어, 총 통신 2.5 MB ([USENIX Security 2024](https://www.usenix.org/conference/usenixsecurity24/presentation/menon), 논문 수치. ePrint 초판은 10.9 GB/s로 적어 판마다 값이 다르다).
  - Piano: 클라이언트가 한 번 전체를 받아 힌트를 만들어 두면 100 GB에서 질의 하나에 서버 계산이 약 12 ms다. 왕복 지연 60 ms를 넣으면 93 ms로 보도됐다 ([CMU 블로그](https://cs.cmu.edu/~csd-phd-blog/2024/piano-private-information-retrieval), 2차 출처. 논문 원문 대조는 못 함).
  - 친구 둘이 공모하지 않는다고 믿으면 두 서버 PIR이 훨씬 싸다. Checklist가 Firefox Safe Browsing을 이 방식으로 돌렸다 ([USENIX Security 2021](https://www.usenix.org/conference/usenixsecurity21/presentation/kogan), 논문 확인). 친구 그래프는 서버 후보가 여럿 있는 구조라 이 가정이 자연스럽다.
  - 가장 단순한 길은 통째로 받기다. SSB는 2~3홉 피드를 통째로 복제하므로 내주는 쪽이 무엇을 읽었는지 알 수 없다 ([SSB 안내서](https://ssbc.github.io/scuttlebutt-protocol-guide/), 문서 확인).
- (b) 왜 부족할 수 있는가. 단일 서버 PIR은 질의마다 데이터베이스 전체를 훑는다. SimplePIR 수치로 어림하면 서재 1 GB는 코어 하나로 질의당 약 0.1초, 10 GB는 약 1초다(어림, 10 GB/s/코어를 그대로 나눔). 이 수치는 서버급 기계(c5n.metal)의 값이다. 저전력 집 박스의 메모리 대역폭은 이번에 재지 않았으므로 몇 배 느릴 수 있다(추정, 출처 없음). 통째로 받기는 서재 크기만큼 통신이 들고, 두 서버 PIR은 비공모 가정이 필요하다.
- (c) 칩이 바꾸는 것. 같은 연산을 더 적은 전력과 시간으로 한다. 그러나 SimplePIR과 YPIR은 이미 메모리 대역폭의 80% 남짓이다. 그래서 데이터를 DRAM에서 칩으로 읽어 오는 한 칩의 속도 이득은 많아야 1.2배쯤이 위로 막힌다(어림, 81%와 83%에서). 큰 이득을 낸 하드웨어는 연산을 데이터 옆으로 옮긴 경우다. INSPIRE(ISCA 2022)는 저장장치 안 ASIC으로 질의 시간을 28.4분에서 36초로 줄였다고 적고 ([NSF 사본](https://par.nsf.gov/servlets/purl/10357545), 검색 요약에서 본 논문 수치. 원문 대조는 못 함), IVE는 이전 PIR 하드웨어보다 처리량이 최대 1,275배라고 적는다 ([arXiv 2512.01574](https://arxiv.org/abs/2512.01574), 논문 수치). 두 결과 모두 큰 데이터베이스와 여러 이용자를 묶어 내주는 서버를 겨냥한다. 친구 몇 명이 쓰는 작은 서재가 아니다.
- 판단: **PIR 자체는 하드웨어 없이 메워진다.** 칩이 필요하다는 주장이 서려면 (i) 서재 크기, (ii) 집 박스의 메모리 대역폭과 전력, (iii) 질의 빈도를 정한 뒤 "소프트웨어 PIR, 두 서버 PIR, 통째로 받기, Piano식 전처리가 모두 예산을 넘는다"를 측정으로 보여야 한다. 지금은 그 측정이 없다.

### 2.3 검색어를 검색해 주는 쪽이 본다 (암호문 위 검색)
- (a) 메운 사례가 있다. Tiptoe는 웹 문서 3억 6천만 개를 동형암호로 의미 검색한다. 질의당 서버 계산 145 코어·초, 통신 56.9 MiB(그중 42.2 MiB는 질의 전에 보냄), 끝에서 끝 지연 2.7초다. 비교 대상인 Coeus는 같은 규모에서 90만 코어·초가 넘고 3 GiB가 든다고 추산한다 ([eprint 2023/1438](https://eprint.iacr.org/2023/1438), 논문 수치).
- (b) 웹 규모에서는 무겁다. 그러나 친구 서재 규모(문서 수천~수십만 개)는 3억 6천만보다 3~5자릿수 작다. 계산이 문서 수에 비례한다고 보면 질의당 1 코어·초에 한참 못 미친다(어림, 비례 가정).
- (c) 더 근본적인 반론이 있다. 친구 서재의 글은 나에게 읽어도 되는 글이다. 그렇다면 색인(또는 임베딩 표)을 통째로 받아 내 박스에서 찾으면 검색어가 밖으로 나가지 않는다. 이때 비용은 색인 크기의 통신 하나다. 칩이 필요하려면 색인이 받기에 너무 크고 동시에 친구 박스 CPU로는 Tiptoe식 계산이 안 된다는 것을 보여야 한다. **하드웨어 없이 못 메운다고 보기 어렵다.**

### 2.4 언제, 얼마나, 누구와 오가는지 (트래픽 분석)
- (a) 소프트웨어로 메우는 길은 덮개 트래픽, 고정 크기 봉투, 혼합망이다. Session과 SimpleX는 이것을 완전히 막지 못한다고 스스로 적는다 (위 표, 문서 확인).
- (b) 통신량과 지연이 든다.
- (c) PIR 칩은 내용 선택만 가린다. 내가 언제 몇 번 질의했는지, 응답이 얼마나 큰지는 친구 박스와 그 사이 망이 계속 본다. **칩으로 메워지지 않는다.** 이것은 프로토콜(고정 크기, 정해진 주기)로 다뤄야 한다.

### 2.5 누가 처음 썼는가 (친구망 안의 출처 추적)
- (a, b) Freenet과 OneSwarm에서 공모하는 이웃이나 통계 기법으로 출처를 좁히는 공격이 실제로 나왔다 (위 표, 논문 수치). Aether도 더미 노드 공격을 스스로 인정한다.
- (c) 칩은 읽기 쪽 PIR을 돕는다. 쓰기와 전달 경로의 출처 은닉은 돕지 않는다. **칩으로 메워지지 않는다.** Riposte 같은 익명 방송 연구가 이 구멍을 겨냥하지만 이번에 읽지 않았다.

### 2.6 칩이 "믿는 하드웨어"라면
과제 설명만으로는 칩이 암호 연산 가속기인지, 내주는 집도 속을 못 보는 신뢰 실행 환경인지 갈리지 않는다. 뒤쪽이라면 선행 사례가 오래됐다. Smith와 Safford가 2000~2001년에 IBM 4758 보안 보조프로세서로 서버가 어느 레코드를 줬는지 모르는 PIR을 설계했고 ([IBM Systems Journal 2001](https://www.cs.dartmouth.edu/~sws/pubs/ss01.pdf), 논문 확인), Signal은 SGX 안에서 연락처 찾기를 돌렸다 ([Signal 블로그 2017](https://signal.org/blog/private-contact-discovery/), 문서 확인). SGX는 접근 패턴이 새고([Oblix](https://www.eecs.berkeley.edu/~raluca/oblix.pdf), 논문 확인), Foreshadow는 원격 증명 열쇠까지 뽑아냈다 ([USENIX Security 2018](https://www.usenix.org/conference/usenixsecurity18/presentation/bulck), 논문 확인). 이 경우 "칩이 구멍을 메운다"는 "칩 제조사와 부채널을 믿는다"로 바뀐다. 친구의 박스를 물리적으로 쥔 친구가 바로 그 공격자다.

## 3. 우리 주장에 불리한 발견

1. **아는 사람끼리만 직접 잇는 구조는 새롭지 않다.** Freenet/Hyphanet darknet 모드("친구의 친구의 친구"를 거쳐 닿음), OneSwarm(친구 간 P2P 파일 공유, 2010), Briar(연락처 사이 직접 동기화, Tor), Cwtch(Tor 위 ed25519 가명), SSB(팔로 그래프 2~3홉 복제)가 이미 같은 축에 있다 (위 표의 출처). 가명이 서명 열쇠라는 점도 Nostr, SSB, Cwtch와 같다.
2. **친구망에도 출처 추적 공격이 실제로 나왔다.** OneSwarm은 공격자 15%에서 90% 넘는 피어가 노출된다 (논문 수치). Freenet은 수사 기관이 쓰는 통계 기법이 있다(정확도는 다툼 중). Aether는 더미 노드로 집 앞까지 좁힐 수 있다고 스스로 적는다. 칩은 이 구멍을 다루지 않는다.
3. **PIR 칩은 새롭지 않다.** INSPIRE(ISCA 2022, 저장장치 안 ASIC), IVE(2025, DRAM 기반 PIR 가속기, 이전 하드웨어 대비 최대 1,275배), GPU PIR([arXiv 2301.10904](https://arxiv.org/abs/2301.10904)), AltoPIR([arXiv 2611.02376](https://arxiv.org/pdf/2611.02376), 제목만 확인)가 있다. 남는 새로움은 "모든 집 박스에 둔다"는 배치뿐이다.
4. **소프트웨어 PIR이 이미 메모리 대역폭에 붙어 있다.** SimplePIR 10 GB/s/코어(대역폭의 81%), YPIR 12.1 GB/s/코어(대역폭의 최대 83%)다 (논문 수치). DRAM에서 데이터를 읽는 칩은 속도로 이기기 어렵다. 이득은 전력, 저사양 박스의 CPU를 비워 두는 것, 또는 데이터 옆 연산이라는 다른 구조에서 나와야 한다.
5. **더 단순한 대안이 구멍을 먼저 닫을 수 있다.** 서재가 작으면 통째로 받기(SSB 방식)로 PIR이 필요 없다. 친구가 둘 이상이면 두 서버 PIR(Checklist류)이 단일 서버 PIR보다 훨씬 싸다. 검색은 색인을 받아 로컬에서 하면 된다. 칩을 정당화하려면 이 셋이 모두 예산을 넘는 서재 크기와 회선 조건을 숫자로 보여야 한다. 지금은 그 숫자가 없다.
6. **칩이 메우지 못하는 구멍이 더 크다.** 질의 시각, 횟수, 응답 크기, 쓰기 출처는 칩과 무관하게 샌다. Session과 SimpleX는 이것을 한계로 적어 두었다.
7. **칩이 신뢰 하드웨어라면 선행 사례와 실패 사례가 함께 있다.** IBM 4758 PIR(2001), Signal SGX(2017)가 있고, SGX는 Foreshadow로 증명 열쇠가 뚫렸다. 박스를 손에 쥔 친구가 바로 부채널 공격자다.
8. **Warpnet은 우리와 가장 가까운 최근 사례지만 반대쪽을 골랐다.** 글쓴이 노드에 직접 붙어 받아 오고 Tor 언급이 없다 ([구조 문서](https://warp-net.github.io/docs/architecture.html), 문서 확인). 우리 구조가 이것보다 나은 것은 친구만 직접 잇는 배치 덕이지 칩 덕이 아니다.

## 못 찾은 것
- Lemmy가 인스턴스 운영자에게 무엇을 남기는지에 대한 공식 문서.
- Aether의 검색, 읽기 기록, 운영 구조에 대한 공식 문서(FAQ의 개인정보 쪽만 읽었다).
- Briar의 검색 기능, Cwtch의 검색 기능.
- 저전력 집 박스(예: ARM 보드)의 메모리 대역폭에서 돌린 SimplePIR이나 YPIR 측정. 2.2의 판단은 이 숫자에 달려 있다.
- INSPIRE 28.4분에서 36초의 원문 대조, Piano 12 ms와 93 ms의 원문 대조.
