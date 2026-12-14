"""Exercise the repair loop with fixed candidates and real Icarus diagnostics."""
from autoverifix.core import DATASET, read_spec, repair
from autoverifix.simulator.icarus import check_rtl

TASK = DATASET / "RTLLM" / "adder_8bit"
from autoverifix.cases import FIXTURES
BENCH = (FIXTURES / "adder_8bit/golden.sv").read_text(encoding="utf-8")


if __name__ == "__main__":
    good = (DATASET.parent / "Result/RTLLM/t1/adder_8bit.v").read_text()
    bad = """module adder_8bit(input [7:0] a,b,input cin,output [7:0] sum,output cout);
    assign sum=a+b+cin;
    assign cout=0;
    endmodule"""
    candidates = iter([bad.replace("cout=0;", "cout=;"), bad, good])
    history = repair(read_spec(TASK), lambda prompt: next(candidates),
                     lambda rtl: check_rtl(rtl, BENCH), TASK.name)
    diagnostics = [row["feedback"] for row in history]
    for item in diagnostics:
        print(item or "PASS")
    if (len(history) != 3 or not diagnostics[0].startswith("compile failed")
            or "FAIL a=" not in diagnostics[1] or diagnostics[2] is not None):
        raise RuntimeError("Unexpected repair sequence")
