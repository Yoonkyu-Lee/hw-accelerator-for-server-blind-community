"""Check low-leakage SRAM port timing and the limits of the row-register clock-gating estimate."""
from decimal import Decimal as D
import unittest

from dynamic_schedule import activation_read_requests, layer_schedule, resident_fractions, row_load_ticks
from dynamic_sizing import ENERGY_FIELDS, HERE, evaluate, read_inputs, sram_wait_cycles
from memory_redesign import low_power_inputs, read_clocks


def macro(size,peripheral,leak,access,cycle):
    return dict(capacity_bytes=size,port_bits=64 if size==4096 else 256,
                cell="lstp",peripheral=peripheral,temperature_k=330,read_pj=D(10),write_pj=D(15),
                leak_mw=D(leak),access_ns=D(access),cycle_ns=D(cycle),area_mm2=D(1),source="selection test")


class MemoryRedesignTest(unittest.TestCase):
    def setUp(self):
        self.values=read_inputs(HERE/"dynamic_inputs.csv")

    def test_low_leakage_choice_respects_response_and_port_cycle(self):
        records=[
            macro(4096,"lstp",".005","1","1"),
            macro(65536,"lstp",".005","2","2"),
            macro(262144,"lop","2","3","3"),
            macro(262144,"lstp",".005","4.01","3"),
            macro(2097152,"lop","8","5","3"),
            macro(2097152,"lstp",".2","5","10.05"),
        ]
        data, memories, selected=low_power_inputs(self.values,records,D(4))
        self.assertEqual(memories,("act64","act256","act2048"))
        self.assertEqual([selected[n]["peripheral"] for n in memories],["lstp","lop","lop"])
        self.assertEqual(data["act2048_read_clocks"],2)
        self.assertEqual(read_clocks(records[-1],D(4)),3)
        self.assertNotIn("act256_read_clocks",self.values)

    def test_anchor_reproduces_activation_request_count_and_row_loads(self):
        rows=layer_schedule(16,1,16,dynamic=False)
        self.assertEqual(sum(sum(activation_read_requests(row).values()) for row in rows),380352)
        self.assertEqual(sum(row_load_ticks(row) for row in rows),314112)

    def test_two_clock_read_charges_only_the_sram_accesses(self):
        rows={row["stage"]:row for row in layer_schedule(16,1,16)}
        values=self.values | {"act4096_read_clocks":2}
        fit=resident_fractions(16,4194304)
        spill=resident_fractions(16,0)
        qkv=rows["qkv"]
        self.assertEqual(sram_wait_cycles(values,"act4096",qkv,fit),qkv["reads"]["n8"]//16)
        self.assertEqual(sram_wait_cycles(values,"act4096",qkv,spill),0)
        self.assertEqual(sram_wait_cycles(self.values,"act4096",qkv,fit),0)

    def test_clock_gate_changes_only_controller_energy_at_same_continuous_point(self):
        v=self.values
        args=(256,v,32,2,"act256",D(2),v["reference_ns"],v["dram_high"])
        a=evaluate(*args,continuous=True)
        b=evaluate(*args,continuous=True,gated=True)
        self.assertEqual(a["active_s"],b["active_s"])
        for key in ENERGY_FIELDS:
            if key!="controller_j":
                self.assertEqual(a[key],b[key])
        self.assertLess(b["controller_j"],a["controller_j"])
        self.assertEqual(b["joules"],sum(b[k] for k in ENERGY_FIELDS))


if __name__=="__main__":
    unittest.main()
