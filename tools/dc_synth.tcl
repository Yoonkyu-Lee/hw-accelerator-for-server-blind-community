# 합성(Design Compiler): 한 분기의 rtl/*.sv(시험대 제외)를 클록 제약을 걸어 합성하고 면적, 타이밍, 전력, QoR 보고서 원문을 남긴다.
# 쓰는 법(저장소 뿌리에서, Synopsys 환경과 라이선스가 잡힌 셸):
#   IDEA=blind-shelf TOP=reduce_q LIB_DB=<.db 경로> PERIOD=4 OUT=<보고서 폴더> COMMIT=$(git rev-parse --short HEAD) \
#     dc_shell -f tools/dc_synth.tcl
# PARAMS가 있으면 맨 위 모듈의 매개변수로 넘긴다(예: PARAMS=AW=8). 모듈의 실체가 둘 이상일 때 하나씩 고르려는 것.
# 남기는 것: OUT/{area,timing,power,qor}.rpt, OUT/meta.txt(도구 버전, 라이브러리, 커밋, 주기, 모듈, 쓴 명령).
# 메모리는 매크로를 만들지 않고 표준 배열 그대로 둔다(플립플롭과 다중화기로 풀린다). 전력은 도구의 기본 활동률로 낸 값이고 배선 부하는
# 라이브러리의 기본 wire load 모형이다.

set idea   $env(IDEA)
set top    $env(TOP)
set db     $env(LIB_DB)
set period $env(PERIOD)
set out    $env(OUT)
set root   [file normalize [file join [file dirname [info script]] ..]]

file mkdir $out
set target_library [list $db]
set link_library   [list * $db]

set files {}
foreach f [lsort [glob [file join $root ideas $idea rtl *.sv]]] {
    if {![string match *_tb.sv $f]} { lappend files $f }
}
analyze -format sverilog $files
set params [expr {[info exists env(PARAMS)] ? $env(PARAMS) : ""}]
if {$params ne ""} { elaborate $top -parameters $params } else { elaborate $top }
current_design $top
link

create_clock -name clk -period $period [get_ports clk]
set ins [remove_from_collection [all_inputs] [get_ports clk]]
set_input_delay 0 -clock clk $ins
set_output_delay 0 -clock clk [all_outputs]

compile -map_effort medium

report_area  > [file join $out area.rpt]
report_timing -max_paths 1 > [file join $out timing.rpt]
report_power > [file join $out power.rpt]
report_qor   > [file join $out qor.rpt]
report_power -hierarchy > [file join $out power_hier.rpt]

set meta [open [file join $out meta.txt] w]
puts $meta "tool: [get_app_var sh_product_version]"
puts $meta "library: $db"
puts $meta "commit: $env(COMMIT)"
puts $meta "top: $top"
puts $meta "params: $params"
puts $meta "period_ns: $period"
puts $meta "files: $files"
puts $meta "commands: analyze -format sverilog; elaborate; create_clock; set_input_delay 0; set_output_delay 0; compile -map_effort medium"
puts $meta "memories: standard arrays mapped to flip-flops and muxes (no macros)"
puts $meta "power: default switching activity, library wire load model"
close $meta
exit
