//! 서재를 부풀리지 않고 원래 크기로 둘 때 조각 하나마다 추가로 드는 일을 잰다.
//! 공개 구현은 서재를 미리 변환(NTT)해 8배 크기로 둔다. 원래 크기로 두면 요청마다 서재 전체를 변환해야 한다.
//! 같은 다항식을 되풀이해 변환하므로 메모리나 저장 장치에서 읽어 오는 비용은 빠진 값이다.
//! 쓰는 법: unpacked <서재 MiB> <스레드 수>
use spiral_rs::poly::{to_ntt, PolyMatrix, PolyMatrixNTT, PolyMatrixRaw};
use spiral_rs::util::{get_seeded_rng, params_from_json};
use std::time::Instant;

/// 다항식 하나가 담는 원본 바이트. 계수 2048개에 계수마다 8비트다.
const BYTES_PER_POLY: usize = 2048;

fn main() {
    let mut args = std::env::args().skip(1);
    let mib: usize = args.next().expect("서재 MiB").parse().expect("정수");
    let threads: usize = args.next().expect("스레드 수").parse().expect("정수");
    let params = params_from_json(
        r#"{"n": 2, "nu_1": 9, "nu_2": 5, "p": 256, "q2_bits": 22, "t_gsw": 7,
            "t_conv": 3, "t_exp_left": 5, "t_exp_right": 5, "instances": 4, "db_item_size": 32768}"#,
    );
    let polys_per_thread = mib * 1048576 / BYTES_PER_POLY / threads;

    let t = Instant::now();
    std::thread::scope(|scope| {
        for _ in 0..threads {
            scope.spawn(|| {
                let mut rng = get_seeded_rng();
                let mut raw = PolyMatrixRaw::random_rng(&params, 1, 1, &mut rng);
                raw.reduce_mod(params.pt_modulus);
                let mut out = PolyMatrixNTT::zero(&params, 1, 1);
                let mut sink = 0u64;
                for _ in 0..polys_per_thread {
                    to_ntt(&mut out, &raw);
                    sink ^= out.data[0];
                }
                std::hint::black_box(sink);
            });
        }
    });
    let s = t.elapsed().as_secs_f64();
    println!("shelf_mib,threads,ntt_s,mib_per_s");
    println!("{},{},{:.3},{:.1}", mib, threads, s, mib as f64 / s);
}
