//! 범용 프로세서 기준선: 글 N건의 int8 토큰 벡터와 물음 토큰 벡터의 MaxSim, 위 10건 고르기.
//! 커널은 AVX-VNNI(vpdpbusd)로 물음 토큰 8개를 한 레지스터의 칸에 두고, 글 토큰의 4바이트를 모든 칸에 펼쳐 곱하고 더한다.
//! 곱과 같은 흐름에서 물음 토큰마다 글 안의 최댓값을 레지스터에 모은다(중간 행렬을 메모리에 쓰지 않는다).
//! 색인의 약속(첫 관문의 index_N.bin): n(i64) T(i64) 글 시작 n개(i64) 토큰 T x 128(i8) 토큰 배율 T(f32).
//! 점수 = 물음 토큰 i마다 qs_i x max_j (s_j x (q8_i · d8_j))의 합. 물음 토큰은 같은 규칙(최대 절댓값/127, 짝수 쪽 반올림)으로 int8.

use std::arch::x86_64::*;
use std::sync::atomic::{AtomicUsize, Ordering};

pub const DIM: usize = 128;
pub const TOPK: usize = 10;
const BLOCK_DOCS: usize = 64; // 스레드가 한 번에 가져가는 글 수(P 코어와 E 코어가 섞여 있어 고르게 나눈다)

pub struct Index<'a> {
    pub n: usize,
    pub t: usize,
    pub starts: &'a [i64],
    pub tok: &'a [i8],
    pub scale: &'a [f32],
}

/// 색인 파일은 신뢰 경계다: 크기의 셈이 넘치지 않는지, 글 시작이 0에서 시작해 늘어나는 차례인지(빈 글 없음),
/// 마지막 글이 토큰 영역 안인지, 파일이 잘리지 않았는지를 여기서 보고 어긋나면 멈춘다. 커널은 이것을 믿는다.
pub fn parse(buf: &[u8]) -> Index<'_> {
    assert!(buf.len() >= 16, "색인 파일이 머리보다 짧다");
    assert!(buf.as_ptr() as usize % 8 == 0, "색인 버퍼가 8바이트에 맞지 않는다");
    let rd = |o: usize| i64::from_le_bytes(buf[o..o + 8].try_into().unwrap());
    let (n, t) = (rd(0), rd(8));
    assert!(n > 0 && t > 0, "글 수와 토큰 수는 양수여야 한다");
    let (n, t) = (n as usize, t as usize);
    let need = (|| 16usize.checked_add(n.checked_mul(8)?)?.checked_add(t.checked_mul(DIM + 4)?))();
    assert!(need.is_some_and(|need| buf.len() >= need), "색인 파일이 잘렸거나 크기의 셈이 넘친다");
    let off = 16 + 8 * n;
    let starts = unsafe { std::slice::from_raw_parts(buf.as_ptr().add(16) as *const i64, n) };
    assert!(starts[0] == 0, "첫 글이 토큰 0에서 시작하지 않는다");
    assert!(starts.windows(2).all(|w| w[0] < w[1]), "글 시작이 늘어나는 차례가 아니다(빈 글 포함)");
    assert!((starts[n - 1] as u64) < t as u64, "마지막 글이 토큰 영역 밖이다");
    unsafe {
        Index {
            n,
            t,
            starts,
            tok: std::slice::from_raw_parts(buf.as_ptr().add(off) as *const i8, t * DIM),
            scale: std::slice::from_raw_parts(buf.as_ptr().add(off + t * DIM) as *const f32, t),
        }
    }
}

impl Index<'_> {
    fn bounds(&self, d: usize) -> (usize, usize) {
        let a = self.starts[d] as usize;
        let b = if d + 1 < self.n { self.starts[d + 1] as usize } else { self.t };
        (a, b)
    }
}

/// 물음: 토큰마다 int8과 배율. 토큰 수는 32의 배수로 채운다(빈 토큰은 배율 0이라 합에 들지 않는다).
pub struct Query {
    pub q8: Vec<i8>,
    pub qs: Vec<f32>,
    pub nq: usize,
}

pub fn quantize(q: &[f32], nq_real: usize) -> Query {
    let nq = nq_real.div_ceil(32) * 32;
    let mut q8 = vec![0i8; nq * DIM];
    let mut qs = vec![0f32; nq];
    for i in 0..nq_real {
        let row = &q[i * DIM..(i + 1) * DIM];
        let s = row.iter().fold(0f32, |m, v| m.max(v.abs())) / 127.0 + 1e-12;
        for c in 0..DIM {
            q8[i * DIM + c] = (row[c] / s).round_ties_even().clamp(-127.0, 127.0) as i8;
        }
        qs[i] = s;
    }
    Query { q8, qs, nq }
}

/// 정답: 곱과 최댓값을 정수와 f32로 그대로 셈한 것(시험이 커널과 대조한다).
pub fn score_scalar(ix: &Index, q: &Query, d: usize) -> f32 {
    let (a, b) = ix.bounds(d);
    let mut total = 0f32;
    for i in 0..q.nq {
        let mut best = f32::NEG_INFINITY;
        for j in a..b {
            let mut acc = 0i32;
            for c in 0..DIM {
                acc += ix.tok[j * DIM + c] as i32 * q.q8[i * DIM + c] as i32;
            }
            best = best.max(acc as f32 * ix.scale[j]);
        }
        total += best * q.qs[i];
    }
    total
}

/// 물음 토큰 32개 묶음마다: 칸 k에 토큰 8a+k의 c..c+4바이트를 둔 레지스터 [g][a], 그리고 u8로 옮긴 몫의 보정 128 x 합.
struct Packed {
    w: Vec<[i32; 8]>, // [묶음][g 32][a 4]
    corr: Vec<[i32; 8]>,
    qs: Vec<[f32; 8]>,
}

fn pack(q: &Query) -> Packed {
    let blocks = q.nq / 32;
    let mut w = vec![[0i32; 8]; blocks * 32 * 4];
    let mut corr = vec![[0i32; 8]; blocks * 4];
    let mut qs = vec![[0f32; 8]; blocks * 4];
    for bl in 0..blocks {
        for a in 0..4 {
            for k in 0..8 {
                let i = bl * 32 + 8 * a + k;
                let row = &q.q8[i * DIM..(i + 1) * DIM];
                corr[bl * 4 + a][k] = 128 * row.iter().map(|&v| v as i32).sum::<i32>();
                qs[bl * 4 + a][k] = q.qs[i];
                for g in 0..32 {
                    let b = [row[4 * g] as u8, row[4 * g + 1] as u8, row[4 * g + 2] as u8, row[4 * g + 3] as u8];
                    w[(bl * 32 + g) * 4 + a][k] = i32::from_le_bytes(b);
                }
            }
        }
    }
    Packed { w, corr, qs }
}

#[target_feature(enable = "avx2,avxvnni")]
unsafe fn score_vnni(ix: &Index, p: &Packed, blocks: usize, d: usize) -> f32 {
    let (a0, b0) = ix.bounds(d);
    let flip = _mm256_set1_epi32(0x8080_8080u32 as i32); // s8 → u8(+128)
    let mut total = _mm256_setzero_ps();
    for bl in 0..blocks {
        let w = p.w.as_ptr().add(bl * 128) as *const __m256i;
        let mut best = [_mm256_set1_ps(f32::NEG_INFINITY); 4];
        for j in a0..b0 {
            let t = ix.tok.as_ptr().add(j * DIM) as *const i32;
            // 짝수와 홀수 g로 누산기를 갈라 사슬 여덟 개(vpdpbusd의 지연을 가린다)
            let mut acc = [_mm256_setzero_si256(); 8];
            for g in (0..32).step_by(2) {
                let x0 = _mm256_xor_si256(_mm256_set1_epi32(t.add(g).read_unaligned()), flip);
                let x1 = _mm256_xor_si256(_mm256_set1_epi32(t.add(g + 1).read_unaligned()), flip);
                for a in 0..4 {
                    acc[a] = _mm256_dpbusd_avx_epi32(acc[a], x0, _mm256_loadu_si256(w.add(g * 4 + a)));
                    acc[4 + a] = _mm256_dpbusd_avx_epi32(acc[4 + a], x1, _mm256_loadu_si256(w.add((g + 1) * 4 + a)));
                }
            }
            let s = _mm256_set1_ps(*ix.scale.get_unchecked(j));
            for a in 0..4 {
                let corr = _mm256_loadu_si256(p.corr.as_ptr().add(bl * 4 + a) as *const __m256i);
                let dot = _mm256_sub_epi32(_mm256_add_epi32(acc[a], acc[4 + a]), corr);
                best[a] = _mm256_max_ps(best[a], _mm256_mul_ps(_mm256_cvtepi32_ps(dot), s));
            }
        }
        for a in 0..4 {
            total = _mm256_add_ps(total, _mm256_mul_ps(best[a], _mm256_loadu_ps(p.qs[bl * 4 + a].as_ptr())));
        }
    }
    let mut lanes = [0f32; 8];
    _mm256_storeu_ps(lanes.as_mut_ptr(), total);
    lanes.iter().sum()
}

pub fn has_vnni() -> bool {
    is_x86_feature_detected!("avx2") && is_x86_feature_detected!("avxvnni")
}

/// 위 k건: (점수, 글 번호), 점수가 큰 차례. 점수가 같으면 번호가 작은 것이 앞.
fn push(top: &mut Vec<(f32, u32)>, s: f32, d: u32) {
    if let Some(&(v, i)) = top.get(TOPK - 1) {
        if !(s > v || (s == v && d < i)) {
            return; // 10위보다 앞서지 못한다(점수가 같으면 번호가 작은 쪽이 앞)
        }
    }
    let at = top.partition_point(|&(v, i)| v > s || (v == s && i < d));
    top.insert(at, (s, d));
    top.truncate(TOPK);
}

/// 모든 글의 점수(시험과 대조용).
pub fn all_scores(ix: &Index, q: &Query) -> Vec<f32> {
    assert!(has_vnni());
    let p = pack(q);
    (0..ix.n).map(|d| unsafe { score_vnni(ix, &p, q.nq / 32, d) }).collect()
}

/// 스레드 threads개가 BLOCK_DOCS건씩 가져가 점수를 내고, 스레드마다의 위 10건을 끝에 합친다.
pub fn search(ix: &Index, q: &Query, threads: usize) -> Vec<(f32, u32)> {
    assert!(has_vnni(), "이 프로세서에 AVX-VNNI가 없다");
    let p = pack(q);
    let blocks = q.nq / 32;
    let next = AtomicUsize::new(0);
    let parts: Vec<Vec<(f32, u32)>> = std::thread::scope(|sc| {
        let hs: Vec<_> = (0..threads)
            .map(|_| {
                sc.spawn(|| {
                    let mut top = Vec::with_capacity(TOPK + 1);
                    loop {
                        let a = next.fetch_add(BLOCK_DOCS, Ordering::Relaxed);
                        if a >= ix.n {
                            break;
                        }
                        for d in a..(a + BLOCK_DOCS).min(ix.n) {
                            push(&mut top, unsafe { score_vnni(ix, &p, blocks, d) }, d as u32);
                        }
                    }
                    top
                })
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    });
    let mut top = Vec::with_capacity(TOPK + 1);
    for part in parts {
        for (s, d) in part {
            push(&mut top, s, d);
        }
    }
    top
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lcg(state: &mut u64) -> u32 {
        *state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        (*state >> 33) as u32
    }

    /// 작은 무작위 색인(글 길이 1~40, 토큰 값의 끝 -127과 127 포함)을 첫 관문의 약속대로 만든다.
    fn synthetic(n: usize, seed: u64) -> Vec<u8> {
        let mut st = seed;
        let lens: Vec<usize> = (0..n).map(|_| 1 + (lcg(&mut st) % 40) as usize).collect();
        let t: usize = lens.iter().sum();
        let mut buf = Vec::new();
        buf.extend_from_slice(&(n as i64).to_le_bytes());
        buf.extend_from_slice(&(t as i64).to_le_bytes());
        let mut at = 0i64;
        for l in &lens {
            buf.extend_from_slice(&at.to_le_bytes());
            at += *l as i64;
        }
        for k in 0..t * DIM {
            let v = if k % 97 == 0 { 127 } else if k % 89 == 0 { -127 } else { (lcg(&mut st) % 255) as i32 - 127 };
            buf.push(v as i8 as u8);
        }
        for _ in 0..t {
            buf.extend_from_slice(&(0.001 + (lcg(&mut st) % 1000) as f32 * 1e-5).to_le_bytes());
        }
        buf
    }

    fn query(nq: usize, seed: u64) -> Query {
        let mut st = seed;
        let q: Vec<f32> = (0..nq * DIM).map(|_| (lcg(&mut st) % 2001) as f32 / 1000.0 - 1.0).collect();
        quantize(&q, nq)
    }

    #[test]
    fn kernel_matches_scalar_reference() {
        if !has_vnni() {
            eprintln!("AVX-VNNI가 없어 커널 시험을 건너뛴다");
            return;
        }
        let mut buf = synthetic(300, 7);
        buf.reserve(8);
        let ix = parse(&buf);
        for (nq, seed) in [(32, 1), (20, 2), (64, 3)] {
            let q = query(nq, seed);
            let got = all_scores(&ix, &q);
            for d in 0..ix.n {
                let want = score_scalar(&ix, &q, d);
                assert!((got[d] - want).abs() <= 1e-4 * want.abs().max(1.0), "글 {d}: {} != {}", got[d], want);
            }
        }
    }

    fn header(buf: &mut [u8], n: i64, t: i64) {
        buf[0..8].copy_from_slice(&n.to_le_bytes());
        buf[8..16].copy_from_slice(&t.to_le_bytes());
    }

    fn set_start(buf: &mut [u8], d: usize, v: i64) {
        buf[16 + 8 * d..24 + 8 * d].copy_from_slice(&v.to_le_bytes());
    }

    fn rejects(buf: Vec<u8>) -> bool {
        std::panic::catch_unwind(move || {
            parse(&buf);
        })
        .is_err()
    }

    #[test]
    fn parse_rejects_starts_out_of_order() {
        let mut buf = synthetic(5, 3);
        let (a, b) = (i64::from_le_bytes(buf[24..32].try_into().unwrap()), i64::from_le_bytes(buf[32..40].try_into().unwrap()));
        set_start(&mut buf, 1, b);
        set_start(&mut buf, 2, a);
        assert!(rejects(buf));
    }

    #[test]
    fn parse_rejects_starts_out_of_range() {
        let mut buf = synthetic(5, 3);
        set_start(&mut buf, 4, 1 << 40);
        assert!(rejects(buf.clone()));
        set_start(&mut buf, 0, -1);
        assert!(rejects(buf));
    }

    #[test]
    fn parse_rejects_sizes_that_overflow_or_are_cut() {
        let buf = synthetic(5, 3);
        assert!(rejects(buf[..buf.len() - 1].to_vec()));
        assert!(rejects(buf[..10].to_vec()));
        let mut big = buf.clone();
        header(&mut big, i64::MAX / 4, 1);
        assert!(rejects(big));
        let mut big = buf;
        header(&mut big, 5, i64::MAX / 64);
        assert!(rejects(big));
    }

    /// 모든 글이 같은 색인: 점수가 모두 같으므로 위 10건은 번호 0~9여야 한다(스레드 수와 무관).
    #[test]
    fn ties_break_by_document_number_for_any_thread_count() {
        if !has_vnni() {
            return;
        }
        let one = synthetic(1, 9);
        let toks = &one[24..];
        let t1 = i64::from_le_bytes(one[8..16].try_into().unwrap()) as usize;
        let n = 2000usize;
        let mut buf = Vec::new();
        buf.extend_from_slice(&(n as i64).to_le_bytes());
        buf.extend_from_slice(&((n * t1) as i64).to_le_bytes());
        for d in 0..n {
            buf.extend_from_slice(&((d * t1) as i64).to_le_bytes());
        }
        for _ in 0..n {
            buf.extend_from_slice(&toks[..t1 * DIM]);
        }
        for _ in 0..n {
            buf.extend_from_slice(&toks[t1 * DIM..t1 * DIM + 4 * t1]);
        }
        let ix = parse(&buf);
        let q = query(32, 4);
        let want: Vec<u32> = (0..TOPK as u32).collect();
        for _ in 0..20 {
            for threads in [1, 2, 8, 22] {
                let got: Vec<u32> = search(&ix, &q, threads).iter().map(|x| x.1).collect();
                assert_eq!(got, want, "스레드 {threads}");
            }
        }
    }

    #[test]
    fn search_returns_the_ten_best_in_order() {
        if !has_vnni() {
            return;
        }
        let buf = synthetic(1000, 11);
        let ix = parse(&buf);
        let q = query(32, 5);
        let all = all_scores(&ix, &q);
        let mut want: Vec<(f32, u32)> = all.iter().enumerate().map(|(d, &s)| (s, d as u32)).collect();
        want.sort_by(|x, y| y.0.partial_cmp(&x.0).unwrap().then(x.1.cmp(&y.1)));
        for threads in [1, 3, 8] {
            assert_eq!(search(&ix, &q, threads), want[..TOPK].to_vec(), "스레드 {threads}");
        }
    }
}
