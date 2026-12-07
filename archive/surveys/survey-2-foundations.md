# The chip as the root of identity: anonymous attestation, device identity, trusted execution environments, and prior cases

Survey date 2026-11-29. Task A (`work/instructions/survey2-foundations-and-proofs.md`). Labels: **published** (a paper's number), **documentation read** (read official documentation, a specification, or source), **read in the repository**, **secondary source** (news, summaries, blogs), **search summary only** (could not open the original and saw only a search result summary), **my argument** (something I reasoned out without a source; read it as estimated). What was not found says "not found". Nothing was run on this laptop.

## 0. At a glance (conclusion first)

1. **"One chip = one identity" already exists and is already used at large scale.** Apple's Private Access Tokens, Android key attestation, and TPM-based anonymous attestation are it. Without any new chip, the security chips of phones and laptops do it.
2. **The way to make someone remotely believe "this key is inside real silicon" was, in every case seen this time, a signature chain of the manufacturer or platform company.** We found no exception. Then the manufacturer is the operator. This collides with our premise that there is no server (5.1, my argument).
3. **On this path, what only works inside a chip is "signing with a key that cannot be taken out" and "measurement of the booted code". Both are the job of a security chip, not an accelerator.** A TPM takes 236 ms to make one anonymous proof (measured, published) while a phone's software takes 23 ms. Even with 100 posts a day, that totals 24 seconds (rough).
4. **"Secretly computing other people's queries inside the chip" does not hold in our model where the box owner is the attacker.** With a DDR5 interposer costing under about 1,000 dollars, the attestation keys of SGX, TDX, and SEV-SNP were extracted (2025). Before that, software attacks had already extracted SGX keys (Foreshadow, SGAxe).
5. **One job that could stand as an accelerator showed up, and it is weak.** The key only signs in the security chip, and proving that signature in zero knowledge is the heavy part (Longfellow: about 1.2 seconds on a phone, published). This heavy work is host-side work outside the key boundary. It belongs to task B. Lattice-based anonymous proofs (signatures of hundreds of KB to MB) are in the NTT family and so match our chip, but have neither standard nor demand.

## 1. Anonymous remote attestation (DAA, EPID, lattice-based)

### 1.1 What is proved and what is hidden
- **DAA (Direct Anonymous Attestation)**: the issuer gives the device (TPM) a membership credential. The device shows by a signature "I am a real device of this group" while hiding which device. Whether two signatures from the same device can be linked is decided by the **basename**. With the same basename they link (same pseudonym), with different ones they do not (published: [LEPID, WISTP 2019](https://link.springer.com/chapter/10.1007/978-3-030-41702-4_2); documentation read: [Intel EPID SDK documentation](https://git-crysp.uwaterloo.ca/miti/linux-sgx-trts-modified/raw/199911ebaf60d068e4641331a06e71462ba8d324/external/epid-sdk-3.0.0/doc/html/Revocation.html)).
- **TPM 2.0 ECDAA**: DAA on the BN-256 curve. The key is used through `TPM2_Commit` and `TPM2_Sign`. **From TCG PC Client Profile 1.05 on, ECDAA, BN_P256, and `TPM2_Commit` are all optional** ([TCG profile 1.06 revision history](https://trustedcomputinggroup.org/wp-content/uploads/TCG-PC-Client-Platform-TPM-Profile-for-TPM-2.0-Version-1.06-Revision-32_5April24.pdf), search summary only). The list of what real TPMs support: not found (we saw only one chip as an example).
- **Intel EPID**: a cousin of DAA. One group public key verifies a signature from any member, and even the issuer does not know the signer. **With a basename they link, without one they do not.** There are four kinds of revocation (group, private-key list, signature list, verifier blacklist). When entries in the signature list grow, every member's signature gets slower (documentation read).
- **Who knows**: at joining, the issuer sees the device's endorsement key (EK) and its certificate. That is how it confirms it is "a real TPM" (Scrappy uses `TPM2_ActivateCredential` and the EK certificate, paper read: [arXiv 2312.00989](https://arxiv.org/abs/2312.00989)). In later signatures, neither the issuer nor the verifier knows who the signer is. **Only the issuer knows "this EK device joined at this time".**
- **Adjusting linkability**: if the basename is fixed to the "community name", a device is always the same pseudonym inside that community (rate limiting becomes possible) and is not linkable with other communities. This matches the structure we called "a pseudonym is a key". The price is that all signatures with the same basename link to each other.

### 1.2 Operations and time (those with measured numbers)
The measurements in Scrappy (rate limiting with DAA and a TPM) are the most direct (published, [arXiv 2312.00989](https://arxiv.org/abs/2312.00989)). The laptop is a Lenovo ThinkPad A285 (Ryzen 5 PRO 2500U), the TPM is an ST33TPHF2ESPI, and the verification servers are two AMD EPYC 7513. Averages over 20 runs.

| Device | Time to make one proof | Note |
|---|---|---|
| TPM (hardware chip) | **243.16 ms** (of which 236 ms cryptography) | |
| Smartphone (software, Pixel 6a) | **26.4 ms** (23 ms cryptography) | The key is a file wrapped by the TEE. The plaintext key is in memory for a moment |
| FIDO hardware token (SoloKey) | 2,771 ms | 80 MHz Cortex-M4 |

- Proof verification is 84.1 ms on one server core (of which 73.7 ms verification). With 50 revocation entries, verification is 151.4 ms (published). The signature is about 660 bytes and end-to-end latency is 0.32 seconds (published).
- **The chip is slower.** The TPM's 236 ms is 10 times slower than the phone software's 23 ms. The same paper explains that the TPM is optimized for DAA and so is one order of magnitude faster than the hardware token. The point: the chip's value is not speed but that **the key cannot be taken out** (my argument).
- CACTI (speed proofs with an SGX extension) says proof generation and verification are within 0.25 seconds (published, [arXiv 2007.10397](https://arxiv.org/abs/2007.10397), USENIX Security 2021).
- Lattice-based (post-quantum) DAA/EPID: the LEPID paper gives as motivation that "platforms will carry accelerators for lattice cryptography". In the signature size comparison, the earlier hash-based EPID is in MB. One real implementation (V-LDAA, on TPM 2.0) is said to have a signature of about 431 kB and sign 37% faster than EC-DAA ([ePrint 2024/464](https://eprint.iacr.org/2024/464.pdf), search summary only, the time table was garbled and could not be read). Another lattice DAA has a signature of about 2 MB (Surrey thesis, search summary only). **Time measured on TPM hardware: not found** (all are CPU software values).

### 1.3 What became of this path in reality (the killed side)
- **ECDAA was dropped from WebAuthn Level 2.** An issue was opened in April 2020 on the grounds that there are no implementations, and in May the mention of ECDAA was removed ([W3C discussion](https://lists.w3.org/Archives/Public/public-webauthn/2020Apr/0143.html), [FIDO survey paper](https://arxiv.org/pdf/2107.00577), search summary only).
- **Intel shut down the EPID attestation service on 2 April 2025.** From the 3rd generation Xeon Scalable (Ice Lake Server) on, EPID is not supported at all and only ECDSA-based DCAP exists. An Intel support document explains that "customers moved toward relying less on Intel" ([Intel support document](https://www.intel.com/content/www/us/en/support/articles/000092568.html), [attestation services page](https://www.intel.com/content/www/us/en/developer/tools/software-guard-extensions/attestation-services.html), search summary only). DCAP has a certificate per platform, so it is not anonymous. A community post writes "the ECDSA-based one loses anonymity" (secondary source). The industry chose **non-anonymous attestation and more control** instead of anonymous attestation.
- **FIDO security keys get anonymity by "putting the same attestation key into 100,000 or more units".** The FIDO explanation says that 100,000 or more of the same model must share one certificate for tracking to be impossible ([FIDO Tech Notes](https://fidoalliance.org/fido-technotes-the-truth-about-attestation/), search summary only, the clause in the specification original not found). If the key leaks, that whole model must be revoked at every server and the devices physically replaced. So the **anonymity set = a manufacturing batch**. Our community has no such manufacturing batch.
- **Extracting ECDAA keys from commercial TPMs**: TPM-FAIL recovered the ECDSA keys of Intel fTPM and STMicro TPM (CC EAL4+ certified) by timing alone (Intel 4 to 20 minutes, STM under 40,000 observations or 80 minutes). The presentation also put ECDAA (BN-256) on the analysis list ([USENIX Sec'20](https://www.usenix.org/conference/usenixsecurity20/presentation/moghimi), [arXiv 1911.05673](https://arxiv.org/abs/1911.05673), search summary only).

## 2. The root of device identity (PUF, key injection, public RTL)

| Method | What makes it "one per chip, cannot be taken out" | Limit |
|---|---|---|
| Apple Secure Enclave | During chip manufacturing, **the random number generator inside the Secure Enclave makes the UID and writes it to fuses.** Even during manufacturing it is not visible from outside, and Apple and its partners do not know it. Derived keys exist only inside the AES engine and even sepOS cannot see them. It does not come out through JTAG either ([Apple Platform Security](https://support.apple.com/guide/security/sec59b0b31ff), documentation read) | The certificate that proves this UID to the outside is signed by Apple (4.1). A developer cannot run their own code inside the Enclave (design in Apple's documentation, my reading) |
| SRAM/ring-oscillator PUF + fuzzy extractor | Manufacturing variation gives almost the same bits at each read. Noise is reduced by error-correcting codes and helper data to produce a key | Helper data can leak key information (biased SRAM), and there is a study where the reconstruction failure probability was measured as larger than the 10^-6 target ([arXiv 1907.12144](https://arxiv.org/pdf/1907.12144), search summary only). **Strong PUFs (those giving many challenge-response pairs) are modeled by machine learning** (arbiter and ring-oscillator PUFs, [Rührmair et al. CCS'10](https://eprint.iacr.org/2010/251), search summary only) |
| OpenTitan (Earl Grey) | Public RTL. It puts keys and device secrets in OTP and builds a DICE-style identity chain | First tape-out in 2023, and a separate Nuvoton chip is used in Google products (Google blog, search summary only). **Even with public RTL, who injects the secrets at manufacturing is not something the design can decide** (my argument) |
| Caliptra | Public RTL (Apache-2.0), DICE chain and DPE API. The specification has the flow of "injecting the UDS at manufacturing" (2.0) | The chip maker injects the UDS. There is an explanation that DICE chain generation at boot is within 200 ms at 400 MHz (secondary source) |
| Tillitis TKey | Open-hardware security key. It derives an app key from a device-unique secret (UDS) and the measurement of the running app | The repository's license field is empty in the API. We did not read it in detail |

Public RTL we confirmed directly (read in the repository): [lowRISC/opentitan](https://github.com/lowRISC/opentitan) (SystemVerilog, Apache-2.0), [chipsalliance/caliptra-rtl](https://github.com/chipsalliance/caliptra-rtl) (SystemVerilog, Apache-2.0), [tillitis/tillitis-key1](https://github.com/tillitis/tillitis-key1) (the repository's language field shows C). Unlike our chip, their job is key storage, hashing, signing, and boot measurement. It is not the volume of big-number computation.

- **Using manufacturing variation as a key and "making someone remotely believe that key is in a chip" are separate matters.** A PUF solves only the first. The second is in 4.1 and 5.1.

## 3. Trusted execution environments (TEE) and their failures

The question is what holds when the owner holding the box is the attacker.

| System | What failed | Source and label |
|---|---|---|
| SGX | **Foreshadow (2018)**: with software alone it extracted the long-term attestation key from Intel's launch and quoting enclaves, and with that key an SGX simulator forged attestations | [USENIX Sec'18](https://foreshadowattack.eu/foreshadow.pdf), search summary only |
| SGX | **SGAxe (2020)**: it got the Quoting Enclave sealing key with CacheOut, took out the device's EPID attestation key, and signed arbitrary quotes. Intel answered that "TCB recovery" invalidates all earlier attestation keys | [SGAxe paper](https://sgaxe.com/files/SGAxe.pdf), search summary only |
| SGX/TDX/SEV-SNP | **TEE.fail (2025)**: with an interposer that plugs into a DDR5 DIMM (reported as parts under 1,000 dollars) it read the memory ciphertext and extracted the attestation key from a fully updated TDX machine. It works even with SEV-SNP's Ciphertext Hiding on. It also broke the attestation of NVIDIA GPU confidential computing. AMD and Intel answered that physical attacks are out of scope. A caveat is that the researchers' setup had one DIMM channel and Intel usually needs several DIMMs | [The Hacker News](https://thehackernews.com/2025/10/new-teefail-side-channel-attack.html), [IEEE S&P'26 poster](https://www.ieee-security.org/TC/SP2026/downloads/posters/sp2026posters-final75.pdf), secondary source and search summary |
| SGX consumer | Intel marked SGX as "deprecated" in 11th and 12th generation Core and removed it from client platforms | [Wikipedia summary](https://en.wikipedia.org/wiki/Software_Guard_Extensions), secondary source |
| Signal contact discovery | Started on SGX in 2017. Later V12 reported finding two enclave-escape vulnerabilities in the contact discovery service (CDSI) and extracting the noise responder's private key. The fix was made on the server side | [Signal blog](https://signal.org/blog/private-contact-discovery/), [CyberInsider](https://cyberinsider.com/signal-flaws-allowed-rogue-servers-to-decrypt-users-contact-queries/), secondary source |
| Keystone, Sanctum | Public RISC-V TEEs. Sanctum does not consider hardware attackers. Keystone generally does not isolate shared microarchitectural resources such as caches and sets its threat model per deployment | [Keystone, EuroSys'20](https://ar5iv.labs.arxiv.org/html/1907.10119), [Sanctorum](https://arxiv.org/pdf/1812.10605), search summary only |

**How to read it**: software attackers have been blocked to some degree by microcode patches, but once an attestation key is extracted, forgery is possible for as long as that key is recognized worldwide. For physical attackers, vendors declare them out of scope. In our model, the neighbor holding the box is exactly that physical attacker (my argument). **We close the path of "making even the serving home unable to see inside" with a TEE.** (This project's chip is not a TEE but cryptographic computation, so it is not caught by this failure. What is caught is the side saying "the chip is the root of identity and attestation".)

## 4. Prior systems where chip = identity

### 4.1 Privacy Pass and Private Access Tokens (the closest, in detail)
**Structure (RFC 9576)**: four roles. **Origin** (the receiving service), **Client** (browser or app), **Attester** (attests something about the client), and **Issuer** (actually issues tokens). The issuer signs, trusting the attester, while knowing nothing about the client. The token is a blind signature, so the server cannot track by identity or over time ([RFC 9576](https://www.rfc-editor.org/rfc/rfc9576.html), [RFC 9578](https://www.rfc-editor.org/rfc/rfc9578.html), documentation read).

**Apple/Cloudflare's real deployment**: Apple's attester **checks the certificate in the device's Secure Enclave and checks that the account is in good standing**, then requests a token from Cloudflare's issuer. The issuer does not know the client and signs trusting the attester. If a token is present, the origin does not show a CAPTCHA. Cloudflare wrote that over 65% of customers use Managed Challenge. In this process the website does nothing ([Cloudflare blog](https://blog.cloudflare.com/eliminating-captchas-on-iphones-and-macs-using-new-standard/), documentation read. [WWDC22 10077](https://developer.apple.com/videos/play/wwdc2022/10077/), search summary only). On the Apple developer forum, an Apple representative answered that "PAT is an industry standard so there is no Apple-specific documentation" ([forum](https://developer.apple.com/forums/thread/806866), search summary only).

**Where it overlaps with our picture and where it differs**:
- Overlap: a key inside the device proves "one real device", and issuance and use are separated, so the site does not know the identity. What users feel is that CAPTCHAs disappear.
- Difference (important): **the attester is Apple.** That is, the manufacturer and the account operator. The trust list is set by the issuer ("The Issuer gets to decide what Attesters it trusts", [Educated Guesswork](https://educatedguesswork.org/posts/private-access-tokens/), secondary source). Since the attester accepts only Apple devices, tokens go only to people Apple has decided on.
- Opposing voices: Google proposed a similar Web Environment Integrity and withdrew it in November 2023 after backlash that it was "DRM for the web" ([The Register](https://www.theregister.com/2023/11/02/google_abandons_web_environment_integrity), secondary source). The same article wrote that Apple's PAT has similar concerns but is less of a problem because Safari's share is small.

**Standards that fit rate limiting (our rule "one identity, a few posts in a set time")**:
- **Rate-Limited Tokens** (IETF draft): the issuer sees the origin and the attester sees the client identification. A separation model ([draft 06](https://www.ietf.org/archive/id/draft-ietf-privacypass-rate-limit-tokens-06.html), search summary only).
- **ARC (Anonymous Rate-Limited Credentials)**: a key-verified anonymous credential. A credential issued once can be shown unlinkably up to a set number of times (presentation limit). Beyond the limit, unlinkability breaks. It extends beyond one-time tokens in that one issuance makes several presentations. It includes a zero-knowledge range proof. The draft status differs between materials (cryptography draft expired, protocol draft version 01 in March 2026), so we cannot pin down the current state ([crypto draft 01](https://datatracker.ietf.org/doc/draft-ietf-privacypass-arc-crypto/01/), documentation read).
- **Scrappy** (DAA+TPM): 1.2 above. One device's identity is the unit of rate limiting. **The authors claim that even if the key inside the device is extracted, rate limiting is kept by preventing joining twice with the same public key** (paper read). My reading: copies with the same basename are the same pseudonym and share the limit (1.1).

### 4.2 Android key attestation (a design that obtains anonymity through distance from the issuer)
- From Android 13, Google made mandatory **Remote Key Provisioning, which instead of injecting private keys at the factory extracts only public keys and has the device receive short-lived certificates over the air when needed.** Each app gets a different attestation key, keys rotate regularly (certificate validity mostly under two months), and by separating the server that verifies keys from the server that issues attestation keys it says "even Google cannot link an attestation key to a particular device" ([Android blog, 2022-03](https://android-developers.googleblog.com/2022/03/upgrading-android-attestation-remote.html), search summary only).
- This structure too has **issuance by Google, which can stop issuing if the device runs known vulnerable software** (same article). Leaked keyboxes are revoked, and there is an observation that many of the ones sold are already-revoked scams ([A-SIT keybox record](https://a-sit-plus.github.io/warden-supreme/technical/android/leakedkeys), secondary source).

### 4.3 Identity per person: Worldcoin, Idena, certificates, e-passports
- **Worldcoin Orb**: "one person, once" through the iris. The secure element in the Orb holds a private signing key and is said to be paired with an NVIDIA Jetson at manufacturing ([Blockworks](https://www.blockworks.com/news/worldcoin-open-source-orb-code), secondary source). Problem: a black market was reported where irises scanned in other countries are bought on the Chinese side at about 30 dollars each. The company answered that the problem is not the iris but the sold World IDs, and that there are hundreds (2023, [Gizmodo](https://gizmodo.com/worldcoin-black-market-iris-data-identity-orb-1850454037), [The Block](https://www.theblock.co/post/231433/worldcoin-iris-black-market), secondary source). Questions from regulators and the criticism that the central database is a honeypot follow ([UNSW](https://www.unsw.edu.au/news/2023/08/worldcoin-is-scanning-eyeballs-to-build-a-global-id-and-finance-), secondary source). An independent evaluation of the error rate of iris-code duplicate detection: not found.
- **Proofs without hardware**: Idena (periodic FLIP tests, started 2019, changed direction in 2022-05), BrightID (social graph), and pseudonym parties (Ford, on-site events) ([Siddarth et al., arXiv 2008.05300](https://arxiv.org/abs/2008.05300), [Ford et al., arXiv 2011.02412](https://arxiv.org/abs/2011.02412), [Ohlhaver et al., Harvard Ash](https://ash.harvard.edu/wp-content/uploads/2024/06/proof-of-personhood_ohlhaver.pdf), abstract level). Siddarth et al. write that objective-credential methods cannot solve "who verifies the verifiers".
- **Personhood credentials**: the issuing body may be a government or not, there are several issuers, and it need not rely on biometrics ([Adler et al. 2024, arXiv 2408.07892](https://arxiv.org/abs/2408.07892), abstract level). Discussion of hardware issuers: not found there.
- **e-passport chip + zero knowledge**: the passport's NFC chip holds data signed by a government, and the signature is proved in zero knowledge to produce "a valid passport" and a domain-specific unique identifier (ZKPassport, Rarimo). Drawback: there is no biometric check when reading the chip, so there is no way to stop borrowed or stolen passports ([ethresear.ch discussion](https://ethresear.ch/t/zero-knowledge-proofs-of-identity-using-electronic-passports/19263), [Safe research](https://safefoundation.org/blog/safe-research-zk-passport-where-are-we-now), secondary source). In this case **the root of uniqueness is the government chips that already number billions on earth. No new chip is needed.**

### 4.4 The form "the chip only signs the key, the host makes the proof"
- The device-bound key of a mobile wallet signs ECDSA (P-256). To present a credential containing that signature unlinkably, the signature verification must be proved in zero knowledge. Google's **Longfellow-zk** reports proof 1.17 seconds and verification 0.68 seconds for an ISO mdoc ECDSA credential (cited as a Pixel 6 Pro, but **the blog in the same paragraph also writes the benchmark machine as a Xeon W-2133 workstation, so it must be checked**) and it is deployed in Google Wallet ([comparison article](https://eid-privacy.github.io/wp0/2025/11/28/crescent-longfellow-showdown.html), secondary source. [repository](https://github.com/google/longfellow-zk), [Google blog](https://blog.google/technology/safety-security/opening-up-zero-knowledge-proof-technology-to-promote-privacy-in-age-assurance/)). Microsoft's **Crescent** is usable only if the verification proof of an mDL credential is precomputed (1.1 GB, 140 seconds, Xeon W-2133, same article). **This proof generation happens outside the key boundary, so an accelerator need not see the key** (my argument). This is the point task B picks up.

## 5. Holes on this path (found ourselves)

### 5.1 The manufacturer is the operator (not blocked by structure)
- **To make someone remotely believe "one chip = one identity", an assurance that the key is in silicon is needed.** In every case seen this time, that assurance was the signature chain of one company or institution: the TPM's EK certificate (manufacturer), Apple UID attestation (Apple), Android attestation keys (Google, and Google also revokes), SGX's EPID/PCK (Intel), the Orb's signing key (Tools for Humanity). We found no exception.
- **Open RTL does not fill this hole.** Even if the design is public, which factory printed it and how a secret was put into each chip is not proved by the design. There is research that separates trusted and untrusted manufacturing processes (Zebra, "Verifiable ASICs": an untrusted factory prints the prover and a trusted factory prints the verifier), but it is for verifying computation and does not replace chip identity ([Wahby et al., S&P 2016](https://eprint.iacr.org/2015/1243), search summary only).
- **A live test**: Intel shut down the EPID service (1.3). If the attester turns off the service, the identity of every chip above it dies. The same requirement as our premise of no server shows up from the opposite side (my argument).
- **Is distributed issuance possible?** There is threshold issuance (Coconut: a credential is made when only some of the issuers gather, signing and verification are several ms to 10 ms, published [arXiv 1802.07344](https://arxiv.org/abs/1802.07344)). But the issuer must confirm "this key is inside a real chip and it is a chip seen for the first time", so the manufacturer root of the EK certificate and a duplicate list are needed. Who holds that duplicate list in a serverless community stays a problem (my argument, no source). **Classification: what we must accept.** It is the same kind of cost as "to join, you must know one existing user" (decision 4).

### 5.2 If you buy several chips, you have several identities (money is a voice)
- The part blocked by structure: under the same basename, one chip is one pseudonym. An emulator has no manufacturer certificate, so joining is rejected. Even if one chip's key is copied to several machines, they make the same pseudonym and share the limit (my argument, 1.1).
- The part not blocked: **buying more physical devices gives more pseudonyms.** The cost has a handle: there are services that rent real devices by the hour. There is a report that cloud Android phone rental costs 0.10 to 0.50 dollars per hour (Group-IB 2026-03, [Malwarebytes](https://www.malwarebytes.com/blog/news/2026/03/criminals-are-renting-virtual-phones-to-bypass-bank-security), secondary source), and since they are real devices they pass Play Integrity and App Attest. The figure that a physical farm costs 600 to 1,600 dollars per unit is from a single secondary source ([Adex](https://adex.com/blog/?p=5750), not verified). Rough: renting one identity with a daily limit of N posts costs about (2.4 to 12 dollars)/N per post. With N=10 that is 0.24 to 1.2 dollars (my calculation, rough by daily rental). **Classification: what we must accept.** If the pseudonym's value is larger than this price, it gets broken.
- **Classification**: a public market price of the chip itself: not found. So there is no direct number for "the cost of buying chips to make identities".

### 5.3 If a chip is stolen, lent, or sold
- Not blocked by structure. The e-passport discussion points to the same thing (no biometric check). A device credential belongs to whoever holds the device. In Worldcoin, a market that actually sells identities appeared (source in 5.2).

### 5.4 Does the moment of buying a chip connect to a real identity?
- At DAA joining, **the issuer sees the EK** (1.1). Later signatures are anonymous. So the place where it can connect is the combination of "the issuer at joining time" and "purchase records (seller, shipping, payment)". In public material we found no evidence that sellers record the EK or serial number. Apple writes that it designed the UID so that even it does not know it (section 2). In our design, if the issuer and the seller are the same, this connection is possible (my argument).
- **Classification**: it can be reduced by separating the issuer from the manufacturer and paying cash, but we could not confirm whether the manufacturer holds the mapping between the serial number printed on the chip and the EK. Accept it or check separately.

### 5.5 Can an emulator cheat?
- Without a key that has a manufacturer certificate, joining fails. But **once a key with a certificate leaks**, an emulator signs with that key: SGAxe, Foreshadow (1.3, section 3), Android keybox leaks (4.2), TPM-FAIL (1.3). The mechanism that blocks it is revocation, and revocation is the issuer's job (5.1). When EPID's signature revocation list grows, every member's signature gets slower (documentation read), and Scrappy's verification becomes 2 times slower with 50 revocations (1.2). **Classification: not blocked by structure but reduced by revocation operations.**
- Partially blocked: with the same basename, one leaked key makes one identity (5.2). Extracting N physical keys gives N identities.

### 5.6 Table of holes

| Hole | Classification | Reason |
|---|---|---|
| An emulator makes identities | **Blocked by structure** (no joining without a manufacturer certificate) | 5.5. But if the certificate leaks, it depends on revocation |
| One chip, several identities | **Blocked by structure** (same basename means one pseudonym) | 1.1 |
| One chip links to other communities | **Blocked by structure** (different basenames do not link) | 1.1 |
| The manufacturer or issuer becomes the operator | **Must accept** (or our premise breaks) | 5.1. Conflicts with the no-server premise |
| Buying several chips gives several identities | **Must accept** | 5.2 |
| Stealing, lending, selling | **Must accept** | 5.3 |
| Link between purchase time and joining time | **Not confirmed, can accept** | 5.4 |
| Key extraction (physical, side channel) | **Can only be reduced** | Section 3. Revocation and cost |
| The holder of the revocation list is the powerful party | **Must accept** | 5.1, 5.5 |

## 6. Conclusion: what can only be done inside a chip, and is it an accelerator?

**List of jobs that are not replaced by protocols (jobs that only work inside a chip)**:

| Job | Why only inside a chip | Security chip or accelerator | Scale of computation |
|---|---|---|---|
| (1) A device key that cannot be taken out | Software cannot stop key copying. Fuses, OTP, masked AES engine | **Security chip** | Key storage and signing. Small |
| (2) Anonymous signing with that key (ECDAA) | If the key leaves the chip, it is copied | **Security chip** | One proof is 236 ms on a TPM and 23 ms in software (published). With 100 posts a day about 24 seconds (rough). **No acceleration needed** |
| (3) Measurement of boot code and the DICE identity chain | If the first code is tampered with, the later chain is meaningless | **Security chip** | Within 200 ms (Caliptra, secondary source) |
| (4) Secretly computing others' queries inside a chip (TEE) | Computation must be hidden from the owner | Not an accelerator but a TEE | **Fails against a physical attacker** (section 3). Does not hold in our model |
| (5) Proof generation (zero knowledge) inside a chip | An assumption that the key must be inside the chip | **No reason to do it inside a chip** | If the key is not used and only the signature is input, it can be done on the host (4.4). About 1.2 seconds (Longfellow, published) |
| (6) Lattice-based (post-quantum) anonymous proofs | Same as above | **The only candidate where the computation is heavy** (NTT family) | Signature 431 kB to MB (search summary only). **No standard, no demand** (even ECDAA was removed from WebAuthn) |

**The course is an ML hardware course, so we write honestly**: (1) to (3) are **just a security chip**. They are not an accelerator. None of the security chips seen this time was said to be bottlenecked by big-number modular arithmetic. The bottlenecks are that the key does not leave the chip and the manufacturer trust chain. (4) does not hold in our threat model. (5) is the most honest form of the "A+B" combination, but the part that needs acceleration is outside the key boundary (task B), and it can come apart from the hypothesis that the chip is the root of identity. Only (6) matches our chip's operation (NTT), but there is no product standing on top of it.

**One line for the orchestrator**: "the chip as the root of identity" already exists and is already used as **a security chip + a manufacturer signature**, and the part that needs an accelerator is not that root but the host-side work of making proofs on top of it. We found no reason in this survey to tie the two hypotheses into one chip.

## 7. Collected findings unfavorable to our claim (in no order)

1. **No new chip is needed**: Apple PAT, Android key attestation, and TPMs already do the same job (4.1, 4.2).
2. **The industry has retreated from anonymous attestation**: ECDAA was removed from WebAuthn (2020), the Intel EPID service ended (2025), and the replacement DCAP is not anonymous (1.3).
3. **The chip is slower than software**: one proof is 236 ms on a TPM and 23 ms in phone software (1.2).
4. **The anonymity set is a manufacturing batch**: FIDO gets anonymity from 100,000 or more of the same attestation key. If the key leaks, the whole model must be revoked (1.3).
5. **We found no way to make a chip identity believable without a manufacturer root** (5.1). Open RTL does not solve it.
6. **A TEE fails against a physical attacker** (section 3). Our box owner is a physical attacker.
7. **Identity can be bought with money**: renting the time of real devices costs 0.10 to 0.50 dollars per hour (secondary source) (5.2).
8. **The root of uniqueness need not be a chip**: e-passports (billions), Idena, BrightID, pseudonym parties (4.3).
9. **An attempt to put hardware attestation into the web was withdrawn after backlash**: WEI (2023) (4.1).
10. **Lattice-based anonymous proofs have large signatures** (431 kB to MB). This is unfavorable to us, whose premise is slow lines.

## 8. What we did not find or could not confirm

- The market price of TPMs or security chips and a direct number for "the value of an identity per unit".
- A list of which commercial TPMs support `TPM2_Commit` and BN-256 (we confirmed only that they are optional).
- Signing time of **lattice-based** DAA measured on TPM hardware (all CPU software).
- The original text of Apple PAT's attester policy (the Apple forum answered that there is no documentation. The WWDC22 video is search summary only).
- The original specification clause of the FIDO 100,000 rule (only the explanation and paper citations).
- The key injection design of Microsoft Pluton and Android StrongBox (did not appear in search).
- Whether the key of the signature Longfellow shows is inside a secure element (we could not read the repository documentation). Whether 1.17 seconds is a phone value or a workstation value (the two sources disagree).
- Whether the Orb's signed iris images can be replayed or forged, and an independent evaluation of iris-code duplicate detection.
- Whether sellers or manufacturers keep the EK or serial number tied to purchase records (5.4).
- ePrint (2024/864 and others) blocks automated requests, so we could not open the originals. The exact time table of lattice DAA was not seen.
- The public date of the Signal CDSI incident (V12) and where Signal uses SGX now.
