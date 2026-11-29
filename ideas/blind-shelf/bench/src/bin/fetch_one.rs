//! 같은 조각 하나를 두 방식으로 저장 장치에서 끝까지 꺼내는 시간을 잰다.
//! 가(raw): 서재를 원래 크기(계수마다 8비트) 파일로 두고, 요청마다 읽고 변환(NTT)하고 훑는다.
//! 나(packed): 서재를 미리 변환한 파일(원래의 8배)로 두고, 요청마다 읽고 훑는다.
//! 쓰는 법: fetch_one <서재 크기 지수> <스레드 수>   (조각 수 = 2^(9+지수), 조각 하나는 32 KiB)
//! 읽기는 운영체제 캐시를 거치지 않는다(FILE_FLAG_NO_BUFFERING). 읽은 것을 메모리에 다 올린 뒤 훑으므로
//! 최고 메모리는 두 방식 모두 서재의 약 8배다. 흘려 가며 계산하는 구현은 아니다.
use rand::rngs::StdRng;
use rand::{RngCore, SeedableRng};
use spiral_rs::arith::{log2_ceil, recenter_mod};
use spiral_rs::client::Client;
use spiral_rs::params::Params;
use spiral_rs::poly::{to_ntt, PolyMatrix, PolyMatrixNTT, PolyMatrixRaw};
use spiral_rs::server::{generate_random_db_and_get_item, process_query, PACKED_OFFSET_2};
use spiral_rs::util::params_from_json;
use std::alloc::{alloc_zeroed, dealloc, Layout};
use std::fs::OpenOptions;
use std::os::windows::fs::{FileExt, OpenOptionsExt};
use std::time::Instant;

/// 조각 하나의 크기. main.rs와 같은 구성이다.
const ITEM_BYTES: usize = 32768;
/// 구성마다 몇 번 재는가. 가운데 값을 쓴다.
const RUNS: usize = 3;
/// Windows의 캐시 없이 읽기 깃발.
const FILE_FLAG_NO_BUFFERING: u32 = 0x2000_0000;
/// 캐시 없이 읽을 때 버퍼 주소와 길이가 맞아야 하는 단위. 섹터 크기의 배수다.
const ALIGN: usize = 4096;
/// 한 번에 읽는 양.
const CHUNK: usize = 16 << 20;
/// 출력 캐시 줄 하나에 드는 u64 수.
const LINE: usize = 8;

/// 캐시 없이 읽기에 맞춘 정렬 버퍼. 바이트로도 u64로도 본다.
struct Buf {
    ptr: *mut u8,
    len: usize,
}
impl Buf {
    fn new(len: usize) -> Buf {
        let ptr = unsafe { alloc_zeroed(Layout::from_size_align(len, ALIGN).unwrap()) };
        assert!(!ptr.is_null(), "메모리 부족");
        let b = Buf { ptr, len };
        b.bytes().fill(0); // 시간 밖에서 쪽을 미리 만진다
        b
    }
    fn bytes(&self) -> &mut [u8] {
        unsafe { std::slice::from_raw_parts_mut(self.ptr, self.len) }
    }
    fn words(&self) -> &mut [u64] {
        unsafe { std::slice::from_raw_parts_mut(self.ptr as *mut u64, self.len / 8) }
    }
}
impl Drop for Buf {
    fn drop(&mut self) {
        unsafe { dealloc(self.ptr, Layout::from_size_align(self.len, ALIGN).unwrap()) }
    }
}

/// 스레드끼리 겹치지 않는 자리에 쓰기 위한 포인터.
#[derive(Clone, Copy)]
struct Shared(*mut u64);
unsafe impl Send for Shared {}
unsafe impl Sync for Shared {}

/// 파일 전체를 캐시 없이 buf에 읽는다. 스레드마다 CHUNK를 번갈아 맡는다.
fn read_uncached(path: &str, buf: &Buf, threads: usize) {
    let f = OpenOptions::new().read(true).custom_flags(FILE_FLAG_NO_BUFFERING).open(path).unwrap();
    assert_eq!(f.metadata().unwrap().len() as usize, buf.len);
    let (base, len) = (buf.ptr as usize, buf.len);
    std::thread::scope(|s| {
        for t in 0..threads {
            let f = &f;
            s.spawn(move || {
                let mut off = t * CHUNK;
                while off < len {
                    let n = CHUNK.min(len - off);
                    let dst = unsafe { std::slice::from_raw_parts_mut((base + off) as *mut u8, n) };
                    let mut done = 0;
                    while done < n {
                        let r = f.seek_read(&mut dst[done..], (off + done) as u64).unwrap();
                        assert!(r > 0, "파일이 짧다");
                        done += r;
                    }
                    off += threads * CHUNK;
                }
            });
        }
    });
}

/// 원래 크기 서재(바이트 순서: instance, trial, 조각, 계수)를 generate_random_db_and_get_item과 같은 꼴로 변환한다.
/// 꼴: v[calc_index([instance, trial, z, ii, j], [instances, trials, poly_len, num_per, dim0])]
///     = NTT 값(첫 법) | NTT 값(둘째 법) << PACKED_OFFSET_2, 여기서 조각 번호 i = j * num_per + ii.
fn convert(params: &Params, raw: &[u8], out: &mut [u64], threads: usize) {
    let (n, items) = (params.poly_len, params.num_items());
    let (num_per, dim0) = (1usize << params.db_dim_2, 1usize << params.db_dim_1);
    assert_eq!(out.len(), raw.len());
    // 이웃한 j 조각 LINE개를 함께 변환해 출력에 연속 LINE단어(캐시 줄 하나)씩 쓴다.
    // 조각마다 따로 쓰면 128 MiB·22스레드에서 변환이 0.508초였다(측정, 이 파일의 앞 판).
    let groups = raw.len() / n / LINE;
    let dst = Shared(out.as_mut_ptr());
    std::thread::scope(|s| {
        for t in 0..threads {
            s.spawn(move || {
                let dst = dst;
                let mut r = PolyMatrixRaw::zero(params, 1, 1);
                let mut f: Vec<PolyMatrixNTT> = (0..LINE).map(|_| PolyMatrixNTT::zero(params, 1, 1)).collect();
                for g in (groups * t / threads)..(groups * (t + 1) / threads) {
                    let slab = g / (items / LINE);
                    let col0 = g % (items / LINE) * LINE; // = ii * dim0 + j0
                    let (ii, j0) = (col0 / dim0, col0 % dim0);
                    for k in 0..LINE {
                        let p = slab * items + (j0 + k) * num_per + ii;
                        for z in 0..n {
                            r.data[z] = recenter_mod(raw[p * n + z] as u64, params.pt_modulus, params.modulus);
                        }
                        to_ntt(&mut f[k], &r);
                    }
                    for z in 0..n {
                        let base = (slab * n + z) * items + col0;
                        for k in 0..LINE {
                            let w = f[k].data[z] | (f[k].data[n + z] << PACKED_OFFSET_2);
                            unsafe { *dst.0.add(base + k) = w };
                        }
                    }
                }
            });
        }
    });
}

/// 원래 크기 서재에서 조각 하나를 decode_response가 내는 꼴과 대조할 행렬로 꺼낸다.
fn item_of<'a>(params: &'a Params, raw: &[u8], i: usize) -> PolyMatrixRaw<'a> {
    let (n, items) = (params.poly_len, params.num_items());
    let mut m = PolyMatrixRaw::zero(params, params.instances * params.n, params.n);
    for inst in 0..params.instances {
        for trial in 0..params.n * params.n {
            let p = (inst * params.n * params.n + trial) * items + i;
            let poly = m.get_poly_mut(inst * params.n + trial / params.n, trial % params.n);
            for z in 0..n {
                poly[z] = raw[p * n + z] as u64;
            }
        }
    }
    m
}

/// 변환 꼴이 공개 구현과 같은지: 공개 구현이 만든 서재에서 조각 하나를 꺼내 내 변환으로 다시 만들어 맞춘다.
fn check_form(params: &Params) {
    let i = params.num_items() / 3;
    let (item, v) = generate_random_db_and_get_item(params, i);
    let (n, items) = (params.poly_len, params.num_items());
    let slabs = params.instances * params.n * params.n;
    let mut raw = vec![0u8; slabs * items * n];
    for inst in 0..params.instances {
        for trial in 0..params.n * params.n {
            let poly = item.get_poly(inst * params.n + trial / params.n, trial % params.n);
            let p = (inst * params.n * params.n + trial) * items + i;
            for z in 0..n {
                raw[p * n + z] = poly[z] as u8;
            }
        }
    }
    let mut mine = vec![0u64; v.as_slice().len()];
    convert(params, &raw, &mut mine, 1);
    let (num_per, dim0) = (1usize << params.db_dim_2, 1usize << params.db_dim_1);
    let col = (i % num_per) * dim0 + i / num_per;
    for slab in 0..slabs {
        for z in 0..n {
            let k = (slab * n + z) * items + col;
            assert_eq!(mine[k], v.as_slice()[k], "변환 꼴이 공개 구현과 다르다 (slab {slab}, z {z})");
        }
    }
}

fn median(mut v: Vec<f64>) -> f64 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v[v.len() / 2]
}

fn main() {
    let mut args = std::env::args().skip(1);
    let nu_2: usize = args.next().expect("지수").parse().expect("정수");
    let threads: usize = args.next().expect("스레드 수").parse().expect("정수");
    // process_query는 rayon을 쓴다. 전역 풀이 처음 만들어지기 전에 스레드 수를 정한다.
    std::env::set_var("RAYON_NUM_THREADS", threads.to_string());
    let cfg = format!(
        r#"{{"n": 2, "nu_1": 9, "nu_2": {nu_2}, "p": 256, "q2_bits": 22, "t_gsw": 7,
            "t_conv": 3, "t_exp_left": 5, "t_exp_right": 5, "instances": 4, "db_item_size": {ITEM_BYTES}}}"#
    );
    let params = params_from_json(&cfg);
    let target = params.num_items() / 3;
    let shelf_mib = (params.num_items() * ITEM_BYTES) as f64 / 1048576.0;

    // 준비(시간 밖): 꼴 확인, 무작위 서재, 두 꼴의 파일, 질의.
    check_form(&params);
    let raw = Buf::new(params.instances * params.n * params.n * params.num_items() * params.poly_len);
    StdRng::seed_from_u64(nu_2 as u64).fill_bytes(raw.bytes()); // p = 256이므로 바이트 하나가 계수 하나다
    let packed = Buf::new(raw.len * 8);
    convert(&params, raw.bytes(), packed.words(), std::thread::available_parallelism().unwrap().get());
    let dir = format!("../../../work/fetch_one_{nu_2}");
    std::fs::create_dir_all(&dir).unwrap();
    let (raw_path, packed_path) = (format!("{dir}/raw.bin"), format!("{dir}/packed.bin"));
    std::fs::write(&raw_path, raw.bytes()).unwrap();
    std::fs::write(&packed_path, packed.bytes()).unwrap();
    let want = item_of(&params, raw.bytes(), target)
        .to_vec(log2_ceil(params.pt_modulus) as usize, params.modp_words_per_chunk());
    drop(raw);
    let mut client = Client::init(&params);
    let keys = client.generate_keys();
    let query = client.generate_query(target);

    println!("method,shelf_mib,threads,run,read_s,ntt_s,scan_s,total_s,correct");
    let raw = Buf::new(packed.len / 8);
    for (method, path) in [("raw", &raw_path), ("packed", &packed_path)] {
        let mut rows = Vec::new();
        for run in 1..=RUNS {
            let t0 = Instant::now();
            let mut ntt_s = 0.0;
            if method == "raw" {
                read_uncached(path, &raw, threads);
                let t1 = Instant::now();
                convert(&params, raw.bytes(), packed.words(), threads);
                ntt_s = t1.elapsed().as_secs_f64();
            } else {
                read_uncached(path, &packed, threads);
            }
            let read_s = t0.elapsed().as_secs_f64() - ntt_s;
            let t2 = Instant::now();
            let response = process_query(&params, &keys, &query, packed.words());
            let scan_s = t2.elapsed().as_secs_f64();
            let ok = client.decode_response(&response) == want;
            let total_s = t0.elapsed().as_secs_f64();
            println!("{method},{shelf_mib:.0},{threads},{run},{read_s:.3},{ntt_s:.3},{scan_s:.3},{total_s:.3},{ok}");
            rows.push((read_s, ntt_s, scan_s, total_s, ok));
            packed.words().fill(0); // 다음 번이 앞의 답을 물려받지 않게
        }
        let col = |f: fn(&(f64, f64, f64, f64, bool)) -> f64| median(rows.iter().map(f).collect());
        println!(
            "{method},{shelf_mib:.0},{threads},med,{:.3},{:.3},{:.3},{:.3},{}",
            col(|r| r.0), col(|r| r.1), col(|r| r.2), col(|r| r.3), rows.iter().all(|r| r.4)
        );
    }
    std::fs::remove_dir_all(&dir).unwrap();
}
