#!/usr/bin/env python3
"""Measure the actual Ai8051U BASIC clock via native USB HID. Default: offline parser tests."""
from __future__ import annotations
import argparse,json,re,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ports"/"v1.4"))
from test_v14_hid import WinHID,Acceptance,has_prompt,line,visible
VERSIONS={"v1.1":b"*MCS-51(tm) BASIC V1.1*", "v1.2a":b"*MCS-51(tm) BASIC V1.2a*", "v1.31":b"*MCS-BASIC-52 V1.31*", "v1.4":b"*MCS-51(tm) BASIC V1.4.beta4/RD2*"}
NUMBER=re.compile(rb"[ \t]*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[ \t]*[Ee][ \t]*[+-]?\d+)?)[ \t]*")
def number(data):
    for part in visible(data).splitlines():
        m=NUMBER.fullmatch(part)
        if m:return float(m.group(1).replace(b" ",b"").replace(b"\t",b""))
    raise ValueError("no numeric result: "+repr(data[-250:]))
def has_number(data):
    try:number(data);return True
    except ValueError:return False
def run(path,version,seconds):
    trace=[]
    with WinHID(path) as hid:
        a=Acceptance(hid,5.0,trace)
        a.exchange("fresh version",b"\r",lambda d: line(d,VERSIONS[version]) and line(d,b"READY") and has_prompt(d))
        a.command("clock off",b"CLOCK 0")
        a.command("preserve default time origin",b"TIME=0")
        a.command("clock on",b"CLOCK 1")
        t1=time.monotonic();v1=number(a.command("start",b"PRINT TIME",has_number))
        time.sleep(seconds)
        t2=time.monotonic();v2=number(a.command("end",b"PRINT TIME",has_number))
        a.command("clock off again",b"CLOCK 0")
        f1=number(a.command("freeze1",b"PRINT TIME",has_number))
        time.sleep(2)
        f2=number(a.command("freeze2",b"PRINT TIME",has_number))
        a.command("arithmetic check",b"PRINT 2+3",lambda d:line(d,b"5"))
        xtal=number(a.command("XTAL query",b"PRINT XTAL",has_number))
        a.command("math functions",b"PRINT ABS(-7),INT(3.75),SQR(81)",lambda d: any(re.fullmatch(rb"\s*7\s+3\s+9\s*",p) for p in visible(d).splitlines()))
        a.command("new program",b"NEW")
        for statement in [b"10 DIM A(3)",b"20 FOR I=1 TO 3",b"30 A(I)=I*2",b"40 NEXT I",b"50 GOSUB 100",b"60 IF S=12 THEN 80",b"70 PRINT 0",b"80 PRINT S",b"90 END",b"100 S=A(1)+A(2)+A(3)",b"110 RETURN"]:
            a.command("program line",statement)
        a.command("program list",b"LIST",lambda d:b"GOSUB" in d and b"RETURN" in d)
        a.command("program run",b"RUN",lambda d:line(d,b"12"))
        a.command("clear test",b"NEW")
    elapsed=t2-t1;board=v2-v1
    return dict(version=version,wall_seconds=round(elapsed,6),board_seconds=round(board,6),relative_error_pct=round(100*(board/elapsed-1),4),freeze_start=f1,freeze_end=f2,freeze_pass=f1==f2,xtal=xtal,core_pass=True,clock_pass=abs(board/elapsed-1)<=0.05)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    p.add_argument("--version",choices=VERSIONS)
    p.add_argument("--hid-path")
    p.add_argument("--seconds",type=float,default=8.0)
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    if not args.run:
        assert number(b">PRINT TIME\r\n 7.0 E-2 \r\n>")==0.07
        assert number(b">PRINT TIME\r\n .195 \r\n>")==0.195
        assert number(b" 11.69\r\n>")==11.69
        assert number(b" 12\r\n>")==12
        print("4 offline numeric parser cases passed")
        return 0
    if not args.version or not args.hid_path or args.seconds<5: p.error("specify version, HID path, and interval >=5 seconds; fresh flashed board required")
    result=run(args.hid_path,args.version,args.seconds)
    data=json.dumps(result,indent=2)
    print(data,flush=True)
    if args.output:
        with args.output.open("x",encoding="utf-8") as f:f.write(data+"\n")
    return 0 if result["clock_pass"] and result["freeze_pass"] else 2
if __name__=="__main__":raise SystemExit(main())
