//! 숨긴 검색의 내주는 박스 기준선. search_baseline <질의.bin> <서재.bin> <스레드 수> <반복 수>.
//! 원본은 운영체제 파일 캐시를 이용해 읽고, 응답 자리별로 변환과 누산을 이어 실행한다.
//! 묶음 수는 256 미만을 지원 범위로 둔다. 곱을 64비트에 쌓고 자리마다 한 번 줄인다.
use spiral_rs::params::Params;
use spiral_rs::poly::{PolyMatrix, PolyMatrixNTT};
use spiral_rs::util::params_from_json;
use spiral_rs::{arith::barrett_coeff_u64, ntt::ntt_forward};
use std::{fs, hint::black_box, thread, time::Instant};

const ROWS: usize = 2;
const WORD: usize = size_of::<u32>();

fn params() -> Params {
    // 공개 구현 기본 법과 변환 길이는 모델의 벡터 헤더로 대조한다.
    params_from_json(
        r#"{"n": 2, "nu_1": 9, "nu_2": 5, "p": 256, "q2_bits": 22, "t_gsw": 7,
            "t_conv": 3, "t_exp_left": 5, "t_exp_right": 5, "instances": 4, "db_item_size": 32768}"#,
    )
}

fn words(bytes: &[u8]) -> impl Iterator<Item = u32> + '_ {
    bytes
        .chunks_exact(WORD)
        .map(|w| u32::from_le_bytes(w.try_into().unwrap()))
}

fn add_product(sum: &mut [u64], left: &[u32], right: &[u64]) {
    for ((sum, &a), &b) in sum.iter_mut().zip(left).zip(right) {
        *sum += u64::from(a) * u64::from(b as u32);
    }
}

fn scan_partition(
    params: &Params,
    query: &[u32],
    shelf: &[u8],
    poly_count: usize,
    first: usize,
    output: &mut [u32],
) -> (f64, f64) {
    let n = params.poly_len;
    let width = params.crt_count * ROWS * n;
    let mut transformed = PolyMatrixNTT::zero(params, 1, 1);
    let transformed = transformed.data.as_mut_slice();
    let mut sums = vec![0u64; width];
    let mut convert = 0.0;
    let mut multiply = 0.0;
    for (offset, ciphertext) in output.chunks_exact_mut(width).enumerate() {
        sums.fill(0);
        for (group, query_rows) in query.chunks_exact(width).enumerate() {
            let start = (group * poly_count + first + offset) * n;
            let raw = &shelf[start..start + n];
            let t = Instant::now();
            for (&q, lane) in params.moduli.iter().zip(transformed.chunks_exact_mut(n)) {
                for (dest, &b) in lane.iter_mut().zip(raw) {
                    *dest = if b <= 128 {
                        u64::from(b)
                    } else {
                        q - (256 - u64::from(b))
                    };
                }
            }
            ntt_forward(params, transformed);
            convert += t.elapsed().as_secs_f64();

            let t = Instant::now();
            for (i, b) in transformed.chunks_exact(n).enumerate() {
                for row in i * ROWS..(i + 1) * ROWS {
                    let lo = row * n;
                    add_product(&mut sums[lo..lo + n], &query_rows[lo..lo + n], b);
                }
            }
            multiply += t.elapsed().as_secs_f64();
        }
        let t = Instant::now();
        for (i, row) in ciphertext.chunks_exact_mut(n).enumerate() {
            for (word, &sum) in row.iter_mut().zip(&sums[i * n..]) {
                *word = barrett_coeff_u64(params, sum, i / ROWS) as u32;
            }
        }
        multiply += t.elapsed().as_secs_f64();
    }
    (convert, multiply)
}

fn scan(params: &Params, query: &[u32], shelf: &[u8], threads: usize) -> (Vec<u32>, f64, f64) {
    let n = params.poly_len;
    let width = params.crt_count * ROWS * n;
    let groups = query.len() / width;
    assert!(groups > 0 && query.len() == groups * width);
    assert_eq!(shelf.len() % (n * groups), 0);
    let poly_count = shelf.len() / n / groups;
    assert!(poly_count > 0 && threads > 0);
    let largest_modulus = *params.moduli.iter().max().unwrap() as u128;
    assert!(largest_modulus.pow(2) * (groups as u128) < u64::MAX as u128);
    let mut output = vec![0; poly_count * width];
    let (convert, multiply) =
        if threads == 1 {
            scan_partition(params, query, shelf, poly_count, 0, &mut output)
        } else {
            let workers = threads.min(poly_count);
            thread::scope(|scope| {
                let mut rest = output.as_mut_slice();
                let mut jobs = Vec::with_capacity(workers);
                for i in 0..workers {
                    let start = i * poly_count / workers;
                    let end = (i + 1) * poly_count / workers;
                    let (dest, next) = rest.split_at_mut((end - start) * width);
                    rest = next;
                    jobs.push(scope.spawn(move || {
                        scan_partition(params, query, shelf, poly_count, start, dest)
                    }));
                }
                jobs.into_iter()
                    .map(|t| t.join().unwrap())
                    .fold((0.0, 0.0), |(a, b), (x, y)| (a + x, b + y))
            })
        };
    (output, convert, multiply)
}

fn response_bytes(output: &[u32]) -> Vec<u8> {
    output.iter().flat_map(|word| word.to_le_bytes()).collect()
}

fn main() {
    let mut args = std::env::args().skip(1);
    let query_path = args.next().expect("질의 파일");
    let shelf_path = args.next().expect("서재 파일");
    let threads = args.next().expect("스레드 수").parse().unwrap();
    let runs: usize = args.next().expect("반복 수").parse().unwrap();
    let params = params();
    println!("run,threads,shelf_bytes,query_bytes,response_bytes,receive_s,read_s,scan_s,convert_worker_s,mac_worker_s,pack_s,total_s,host_pct");
    for run in 1..=runs {
        let begin = Instant::now();
        let query_bytes = fs::read(&query_path).unwrap();
        assert_eq!(query_bytes.len() % WORD, 0);
        let query: Vec<_> = words(&query_bytes).collect();
        let receive = begin.elapsed().as_secs_f64();
        let t = Instant::now();
        let shelf = fs::read(&shelf_path).unwrap();
        let read = t.elapsed().as_secs_f64();
        let t = Instant::now();
        let (output, convert, mac) = scan(&params, &query, &shelf, threads);
        let scan = t.elapsed().as_secs_f64();
        let t = Instant::now();
        let response = response_bytes(&output);
        black_box(&response);
        let pack = t.elapsed().as_secs_f64();
        let total = begin.elapsed().as_secs_f64();
        let host = 100.0 * (receive + read + pack) / total;
        println!("{run},{threads},{},{},{},{receive:.9},{read:.9},{scan:.9},{convert:.9},{mac:.9},{pack:.9},{total:.9},{host:.6}",
                 shelf.len(), query_bytes.len(), response.len());
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{path::Path, process::Command};

    #[test]
    fn checked_in_fixture_matches_current_python_model() {
        let bench = Path::new(env!("CARGO_MANIFEST_DIR"));
        let result = Command::new("python")
            .args(["-X", "utf8"])
            .env("PYTHONPATH", bench.parent().unwrap().join("model"))
            .arg(bench.join("search_vector.py"))
            .arg("--check")
            .output()
            .expect("참조 모델을 실행할 Python");
        assert!(result.status.success(), "{}", String::from_utf8_lossy(&result.stderr));
    }

    #[test]
    fn compares_every_response_byte_to_python() {
        let fixture = include_bytes!("../../search_vector.bin");
        let header: Vec<_> = words(&fixture[..6 * WORD]).map(|v| v as usize).collect();
        let params = params();
        assert_eq!(
            header[..3],
            [
                params.poly_len,
                params.moduli[0] as usize,
                params.moduli[1] as usize
            ]
        );
        let (groups, polys, query_len) = (header[3], header[4], header[5]);
        let query_start = 6 * WORD;
        let shelf_start = query_start + query_len;
        let answer_start = shelf_start + groups * polys * params.poly_len;
        let query: Vec<_> = words(&fixture[query_start..shelf_start]).collect();
        for threads in [1, 2] {
            let (output, _, _) = scan(
                &params,
                &query,
                &fixture[shelf_start..answer_start],
                threads,
            );
            assert_eq!(response_bytes(&output), fixture[answer_start..]);
        }
    }
}
