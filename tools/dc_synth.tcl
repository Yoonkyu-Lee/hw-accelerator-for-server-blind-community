# Use Design Compiler to synthesize one attempt's rtl/*.sv (excluding testbenches) with a clock constraint. Save raw area, timing, power, and QoR reports.
# Run from the repository root in a shell with the Synopsys environment and license configured:
#   IDEA=attempt2-private-search TOP=reduce_q LIB_DB=<.db path> PERIOD=4 OUT=<report directory> COMMIT=$(git rev-parse --short HEAD) \
#     dc_shell -f tools/dc_synth.tcl
# Optional PARAMS passes parameters to the top module, for example PARAMS=AW=8, to select among configurations.
# Outputs: OUT/{area,timing,power,qor}.rpt and OUT/meta.txt (tool version, library, commit, period, module, and command).
# Standard arrays become flip-flops and multiplexers. Power uses the tool's default activity rates,
# and wire loads use the library's default model.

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
foreach f [lsort [glob [file join $root $idea rtl *.sv]]] {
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
