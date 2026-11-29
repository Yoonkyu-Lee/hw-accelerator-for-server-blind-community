//! 범용 프로세서 기준선: 서재 크기를 바꿔 가며 눈 가리고 조각 하나를 꺼내는 데 걸리는 시간을 잰다.
//! 쓰는 법: shelf-bench <서재 크기 지수...>   (조각 수 = 2^(9+지수), 조각 하나는 32 KiB)
//! 답이 맞는지도 확인한다. 틀린 답을 낸 구성의 시간은 의미가 없다.
use spiral_rs::arith::log2_ceil;
use spiral_rs::client::Client;
use spiral_rs::server::{generate_random_db_and_get_item, process_query};
use spiral_rs::util::params_from_json;
use std::time::Instant;

/// 조각 하나의 크기. spiral-rs 저자의 시험이 쓰는 구성에서 가져왔다.
const ITEM_BYTES: usize = 32768;
/// 한 구성을 몇 번 재는가. 가장 빠른 값을 쓴다.
const RUNS: usize = 3;

fn main() {
    let exps: Vec<usize> = std::env::args().skip(1).map(|a| a.parse().expect("지수는 정수")).collect();
    println!("items,item_bytes,shelf_mib,shelf_ram_mib,keys_bytes,query_bytes,response_bytes,best_s,mib_per_s,correct");
    for nu_2 in exps {
        let cfg = format!(
            r#"{{"n": 2, "nu_1": 9, "nu_2": {nu_2}, "p": 256, "q2_bits": 22, "t_gsw": 7,
                "t_conv": 3, "t_exp_left": 5, "t_exp_right": 5, "instances": 4, "db_item_size": {ITEM_BYTES}}}"#
        );
        let params = params_from_json(&cfg);
        let items = params.num_items();
        let target = items / 3;

        let mut client = Client::init(&params);
        let keys = client.generate_keys();
        let query = client.generate_query(target);
        let (want_item, shelf) = generate_random_db_and_get_item(&params, target);

        let mut best = f64::MAX;
        let mut response = Vec::new();
        for _ in 0..RUNS {
            let t = Instant::now();
            response = process_query(&params, &keys, &query, shelf.as_slice());
            best = best.min(t.elapsed().as_secs_f64());
        }

        let got = client.decode_response(response.as_slice());
        let want = want_item.to_vec(log2_ceil(params.pt_modulus) as usize, params.modp_words_per_chunk());
        let shelf_mib = (items * ITEM_BYTES) as f64 / 1048576.0;
        println!(
            "{},{},{:.0},{:.0},{},{},{},{:.3},{:.1},{}",
            items, ITEM_BYTES, shelf_mib, (shelf.as_slice().len() * 8) as f64 / 1048576.0,
            keys.serialize().len(), query.serialize().len(), response.len(), best, shelf_mib / best, got == want
        );
    }
}
