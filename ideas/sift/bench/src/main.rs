//! 재기: 색인을 메모리에 읽거나(mem) 사상하거나(mmap) 캐시를 거치지 않고 여러 줄로 나란히 처음 읽어(cold) 물음마다 위 10건을 고르고,
//! 시간과 패키지 에너지(RAPL, Windows PDH의 누적 에너지 계기)를 JSON 한 줄로 찍는다.
//! 쓰는 법: sift-bench run <색인> <물음> <스레드> <mem|mmap> <최소 초>
//!          sift-bench cold <색인> <물음> <스레드> <읽는 줄 수>
//!          sift-bench scores <색인> <물음> <출력>   (물음 0의 모든 글 점수, numpy 구현과 대조용)
//! 물음 파일: nq(i64), 물음마다 토큰 수(i64)와 토큰 x 128 f32.
//! 알려진 한계: 물음은 32토큰 묶음으로 채워 모든 자리를 셈한다(첫 관문의 물음 20개 가운데 실제 32토큰은 11개, 프로세서에 조금 불리한 쪽).
//! 물음 한 번의 시간에는 물음의 재배치, 전체 훑기, 위 10건 합치기가 들고, 물음 파일 읽기와 int8 양자화, 색인 올리기, 예열은 빠진다.

use maxsim::*;
use std::ffi::c_void;
use std::time::Instant;

#[link(name = "pdh")]
extern "system" {
    fn PdhOpenQueryW(src: *const u16, user: usize, q: *mut isize) -> u32;
    fn PdhAddEnglishCounterW(q: isize, path: *const u16, user: usize, c: *mut isize) -> u32;
    fn PdhCollectQueryData(q: isize) -> u32;
    fn PdhGetRawCounterValue(c: isize, kind: *mut u32, v: *mut RawCounter) -> u32;
}

#[link(name = "kernel32")]
extern "system" {
    fn CreateFileW(name: *const u16, access: u32, share: u32, sec: *mut c_void, disp: u32, flags: u32, tmpl: isize) -> isize;
    fn CreateFileMappingW(f: isize, sec: *mut c_void, prot: u32, hi: u32, lo: u32, name: *const u16) -> isize;
    fn MapViewOfFile(m: isize, access: u32, hi: u32, lo: u32, len: usize) -> *mut c_void;
    fn ReadFile(f: isize, buf: *mut c_void, n: u32, got: *mut u32, ov: *mut c_void) -> i32;
    fn SetFilePointerEx(f: isize, dist: i64, newp: *mut i64, how: u32) -> i32;
    fn CloseHandle(h: isize) -> i32;
    fn VirtualAlloc(p: *mut c_void, n: usize, kind: u32, prot: u32) -> *mut c_void;
}

#[repr(C)]
#[derive(Default)]
struct RawCounter {
    status: u32,
    stamp: [u32; 2],
    first: i64,
    second: i64,
    count: u32,
}

const PWH_J: f64 = 3600e-12;

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

struct Meter {
    q: isize,
    c: Vec<isize>,
}

impl Meter {
    fn new() -> Meter {
        let mut q = 0;
        assert_eq!(unsafe { PdhOpenQueryW(std::ptr::null(), 0, &mut q) }, 0);
        let c = ["PKG", "DRAM"]
            .iter()
            .map(|ch| {
                let mut h = 0;
                let path = wide(&format!(r"\Energy Meter(RAPL_Package0_{ch})\Energy"));
                assert_eq!(unsafe { PdhAddEnglishCounterW(q, path.as_ptr(), 0, &mut h) }, 0);
                h
            })
            .collect();
        Meter { q, c }
    }
    fn read(&self) -> (Instant, Vec<f64>) {
        assert_eq!(unsafe { PdhCollectQueryData(self.q) }, 0);
        let v = self
            .c
            .iter()
            .map(|&h| {
                let mut r = RawCounter::default();
                assert_eq!(unsafe { PdhGetRawCounterValue(h, std::ptr::null_mut(), &mut r) }, 0);
                r.first as f64 * PWH_J
            })
            .collect();
        (Instant::now(), v)
    }
    /// 구간의 (초, 패키지 J, DRAM J)
    fn window<R>(&self, f: impl FnOnce() -> R) -> (R, f64, f64, f64) {
        let (t0, e0) = self.read();
        let r = f();
        let (t1, e1) = self.read();
        (r, (t1 - t0).as_secs_f64(), e1[0] - e0[0], e1[1] - e0[1])
    }
    fn idle_w(&self, secs: f64) -> f64 {
        let (_, dt, pkg, _) = self.window(|| std::thread::sleep(std::time::Duration::from_secs_f64(secs)));
        pkg / dt
    }
}

fn read_queries(path: &str) -> Vec<Query> {
    let b = std::fs::read(path).expect("물음 파일");
    let rd = |o: usize| i64::from_le_bytes(b[o..o + 8].try_into().unwrap()) as usize;
    let mut at = 8;
    (0..rd(0))
        .map(|_| {
            let nq = rd(at);
            at += 8;
            let v: Vec<f32> = b[at..at + nq * DIM * 4].chunks_exact(4).map(|c| f32::from_le_bytes(c.try_into().unwrap())).collect();
            at += nq * DIM * 4;
            quantize(&v, nq)
        })
        .collect()
}

/// 8바이트에 맞춘 메모리에 파일 전체를 읽는다.
fn read_mem(path: &str) -> Vec<u64> {
    use std::io::Read;
    let len = std::fs::metadata(path).expect("색인 파일").len() as usize;
    let mut v = vec![0u64; len.div_ceil(8)];
    let bytes = unsafe { std::slice::from_raw_parts_mut(v.as_mut_ptr() as *mut u8, len) };
    std::fs::File::open(path).unwrap().read_exact(bytes).unwrap(); // 사본 없이 곧바로(30만 건은 7.3 GB)
    v
}

fn map_file(path: &str) -> &'static [u8] {
    let len = std::fs::metadata(path).unwrap().len() as usize;
    unsafe {
        let f = CreateFileW(wide(path).as_ptr(), 0x8000_0000, 1, std::ptr::null_mut(), 3, 0x80, 0);
        assert!(f != -1, "열 수 없다");
        let m = CreateFileMappingW(f, std::ptr::null_mut(), 0x02, 0, 0, std::ptr::null());
        assert!(m != 0);
        let p = MapViewOfFile(m, 0x0004, 0, 0, 0);
        assert!(!p.is_null());
        std::slice::from_raw_parts(p as *const u8, len)
    }
}

/// 캐시를 거치지 않는 읽기(FILE_FLAG_NO_BUFFERING)를 줄 lanes개가 나란히: 줄마다 제 핸들로 제 구간을 64 MB씩.
fn read_cold(path: &str, lanes: usize) -> &'static [u8] {
    let len = std::fs::metadata(path).unwrap().len() as usize;
    let sector = 4096usize;
    let alloc = len.div_ceil(sector) * sector;
    let p = unsafe { VirtualAlloc(std::ptr::null_mut(), alloc, 0x3000, 0x04) } as usize;
    assert!(p != 0);
    let per = alloc.div_ceil(lanes).div_ceil(sector) * sector;
    let name = wide(path);
    std::thread::scope(|sc| {
        for k in 0..lanes {
            let name = &name;
            sc.spawn(move || unsafe {
                let (a, b) = (k * per, ((k + 1) * per).min(alloc));
                if a >= b {
                    return;
                }
                let f = CreateFileW(name.as_ptr(), 0x8000_0000, 1, std::ptr::null_mut(), 3, 0x2000_0000, 0);
                assert!(f != -1);
                assert!(SetFilePointerEx(f, a as i64, std::ptr::null_mut(), 0) != 0);
                let mut at = a;
                while at < b {
                    let want = (b - at).min(1 << 26) as u32;
                    let mut got = 0u32;
                    assert!(ReadFile(f, (p + at) as *mut c_void, want, &mut got, std::ptr::null_mut()) != 0);
                    at += got as usize;
                    if got < want {
                        break; // 파일 끝
                    }
                }
                CloseHandle(f);
            });
        }
    });
    unsafe { std::slice::from_raw_parts(p as *const u8, len) }
}

fn pct(v: &mut [f64], p: f64) -> f64 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v[((v.len() - 1) as f64 * p).round() as usize]
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let vnni = has_vnni();
    match a[1].as_str() {
        "run" => {
            let (path, threads, mode, min_s): (&str, usize, &str, f64) = (&a[2], a[4].parse().unwrap(), &a[5], a[6].parse().unwrap());
            let qs = read_queries(&a[3]);
            let mem;
            let buf: &[u8] = if mode == "mem" {
                mem = read_mem(path);
                unsafe { std::slice::from_raw_parts(mem.as_ptr() as *const u8, std::fs::metadata(path).unwrap().len() as usize) }
            } else {
                map_file(path)
            };
            let ix = parse(buf);
            let short: Vec<&Query> = qs.iter().filter(|q| q.nq == 32).collect();
            for q in &short {
                search(&ix, q, threads); // 데우기(mmap이면 쪽을 메모리에 올린다)
            }
            let meter = Meter::new();
            let idle_before = meter.idle_w(5.0);
            let mut times = Vec::new();
            let (passes, dt, pkg, dram) = meter.window(|| {
                let start = Instant::now();
                let mut passes = 0;
                while passes < 3 || start.elapsed().as_secs_f64() < min_s {
                    for q in &short {
                        let t = Instant::now();
                        std::hint::black_box(search(&ix, q, threads));
                        times.push(t.elapsed().as_secs_f64());
                    }
                    passes += 1;
                }
                passes
            });
            let idle_after = meter.idle_w(5.0);
            let long = qs.iter().find(|q| q.nq > 32);
            let t_long = long.map(|q| {
                let t = Instant::now();
                search(&ix, q, threads);
                t.elapsed().as_secs_f64()
            });
            let nq = times.len() as f64;
            let idle = (idle_before + idle_after) / 2.0;
            let touched = ix.t * (DIM + 4) + 8 * ix.n;
            let mean = times.iter().sum::<f64>() / nq;
            println!(
                "{{\"mode\":\"{mode}\",\"n\":{},\"tokens\":{},\"threads\":{threads},\"vnni\":{vnni},\"queries\":{nq},\"passes\":{passes},\"seconds\":{dt:.3},\
                 \"q_mean_s\":{mean:.6},\"q_p95_s\":{:.6},\"pkg_j_per_q\":{:.4},\"inc_j_per_q\":{:.4},\"dram_j_per_q\":{:.4},\
                 \"idle_w_before\":{idle_before:.2},\"idle_w_after\":{idle_after:.2},\"touched_bytes\":{touched},\"effective_gbps\":{:.2},\
                 \"macs\":{},\"q256_s\":{}}}",
                ix.n,
                ix.t,
                pct(&mut times, 0.95),
                pkg / nq,
                (pkg - idle * dt) / nq,
                dram / nq,
                touched as f64 / mean / 1e9,
                32 * ix.t * DIM,
                t_long.map_or("null".into(), |t| format!("{t:.4}"))
            );
        }
        "cold" => {
            let (path, threads, lanes): (&str, usize, usize) = (&a[2], a[4].parse().unwrap(), a[5].parse().unwrap());
            let qs = read_queries(&a[3]);
            let meter = Meter::new();
            let idle = meter.idle_w(5.0);
            let ((read_s, comp_s), dt, pkg, _) = meter.window(|| {
                let t = Instant::now();
                let buf = read_cold(path, lanes);
                let r = t.elapsed().as_secs_f64();
                let ix = parse(buf);
                let t = Instant::now();
                std::hint::black_box(search(&ix, &qs[0], threads));
                (r, t.elapsed().as_secs_f64())
            });
            let len = std::fs::metadata(path).unwrap().len() as f64;
            println!(
                "{{\"mode\":\"cold\",\"file_bytes\":{len},\"threads\":{threads},\"lanes\":{lanes},\"read_s\":{read_s:.4},\"read_gbps\":{:.3},\
                 \"compute_s\":{comp_s:.4},\"total_s\":{dt:.4},\"pkg_j\":{pkg:.3},\"inc_j\":{:.3},\"idle_w\":{idle:.2}}}",
                len / read_s / 1e9,
                pkg - idle * dt
            );
        }
        "scores" => {
            let mem = read_mem(&a[2]);
            let len = std::fs::metadata(&a[2]).unwrap().len() as usize;
            let ix = parse(unsafe { std::slice::from_raw_parts(mem.as_ptr() as *const u8, len) });
            let qs = read_queries(&a[3]);
            let s = all_scores(&ix, &qs[0]);
            std::fs::write(&a[4], s.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<u8>>()).unwrap();
            let top = search(&ix, &qs[0], 8);
            println!("{:?}", top);
        }
        other => panic!("모르는 명령 {other}"),
    }
}
