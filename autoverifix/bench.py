"""Small unsigned designs, sampled after settling or after one positive edge."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Design:
    top: str
    inputs: dict[str, int]
    outputs: dict[str, int]
    clock: str | None = None
    sample_before_edge: bool = False

    def __post_init__(self):
        if self.sample_before_edge and not self.clock:
            raise ValueError("Pre-edge sampling requires a clock")
        names = [*self.inputs, *self.outputs] + ([self.clock] if self.clock else [])
        if not self.inputs or not self.outputs or len(names) != len(set(names)):
            raise ValueError("Missing or duplicate ports")
        if not all(re.fullmatch(r"[A-Za-z_]\w*", key, re.ASCII) for key in [self.top, *names]):
            raise ValueError("Invalid identifier")
        if not all(type(w) is int and 1 <= w <= 4096 for w in [*self.inputs.values(), *self.outputs.values()]):
            raise ValueError("Invalid bit width")

    def vector(self, values):
        if not isinstance(values, list) or len(values) != len(self.inputs):
            raise ValueError(f"Expected columns {list(self.inputs)}")
        row = dict(zip(self.inputs, values))
        validate(row, self.inputs)
        return row


def validate(row, ports):
    if not isinstance(row, dict) or row.keys() != ports.keys():
        raise ValueError(f"Expected ports {list(ports)}, got {row}")
    for name, width in ports.items():
        if type(row[name]) is not int or not 0 <= row[name] < 1 << width:
            raise ValueError(f"Invalid value for {name}[{width}]: {row[name]}")


def build_tb(design, trace):
    if not trace:
        raise ValueError("Empty trace")
    lines = ["\x60timescale 1ns/1ps", "module testbench;"]
    ports = []
    for kind, group in [("reg", design.inputs), ("wire", design.outputs)]:
        for key, width in group.items():
            lines.append(f"  {kind} [{width-1}:0] p_{key};")
            ports.append(f".{key}(p_{key})")
    if design.clock:
        lines.append("  reg tb_clk;")
        ports.append(f".{design.clock}(tb_clk)")
    lines.extend([f"  {design.top} dut({', '.join(ports)});", "  initial begin"])
    if design.clock:
        lines.append("    tb_clk = 0;")
    for idx, row in enumerate(trace):
        validate(row["inputs"], design.inputs)
        validate(row["expected"], design.outputs)
        for name, width in design.inputs.items():
            lines.append(f"    p_{name} = {width}'d{row['inputs'][name]};")
        if design.sample_before_edge:
            lines.append("    #4;")
        else:
            lines.append("    #4; tb_clk = 1; #1;" if design.clock else "    #1;")
        fmt = " ".join("%b" for _ in design.outputs)
        signals = ", ".join("p_" + port for port in design.outputs)
        lines.append(f'    $display("AVF {idx} {fmt}", {signals});')
        if design.sample_before_edge:
            lines.append("    #1; tb_clk = 1; #4; tb_clk = 0; #1;")
        elif design.clock:
            lines.append("    #4; tb_clk = 0; #1;")
    lines.extend(['    $display("AVF_DONE");', "    $finish;", "  end", "endmodule"])
    return "\n".join(lines) + "\n"


def compare(design, trace, log):
    rows = [s.split() for s in log.splitlines() if s.startswith("AVF")]
    if not trace or len(rows) != len(trace)+1 or rows[-1] != ["AVF_DONE"]:
        raise ValueError("Incomplete or duplicate simulation trace")
    actuals, mismatches = [], []
    for index, (row, sample) in enumerate(zip(rows, trace)):
        if row[:2] != ["AVF", str(index)] or len(row) != len(design.outputs)+2:
            raise ValueError("Trace format or cycle order mismatch")
        actual = {}
        for (name, width), bits in zip(design.outputs.items(), row[2:]):
            if len(bits) != width or not re.fullmatch("[01xz]+", bits.lower()):
                raise ValueError("Malformed sample")
            value = bits if re.search("[xz]", bits.lower()) else int(bits, 2)
            actual[name] = value
            if value != sample["expected"][name]:
                mismatches.append(dict(cycle=index, inputs=sample["inputs"], signal=name,
                                       expected=sample["expected"][name], actual=value))
        actuals.append(actual)
    return actuals, mismatches
