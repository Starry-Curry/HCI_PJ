"""An isolated, small input for one selected version of wheel. Never builds third party packages."""
import base64, contextlib, csv, hashlib, io, json, os, sys, zipfile
from pathlib import Path

def record(data):
    output=io.StringIO()
    w=csv.writer(output)
    for key,payload in data.items():
        h=base64.urlsafe_b64encode(hashlib.sha256(payload).digest()).rstrip(b"=").decode()
        w.writerow([key,"sha256="+h,len(payload)])
    w.writerow(["demo-1.0.dist-info/RECORD","",""])
    return output.getvalue().encode()

def probe(key,edge):
    src=Path.cwd()/"src"
    sys.path.insert(0,str(src))
    # The oldest snapshot normally receives this metadata-only module from setuptools_scm.
    if key=="W01":
        (src/"wheel/_version.py").write_text('version = "0+fixture"'+chr(10),"ascii")
    from wheel.wheelfile import WheelFile,WheelError
    assert Path(sys.modules["wheel.wheelfile"].__file__).resolve().is_relative_to(src.resolve())
    info="demo-1.0.dist-info"
    payload=b"test-data\n"
    meta=b"Wheel-Version: 1.0\r\nGenerator: hci\r\nRoot-Is-Purelib: true\r\nTag: py3-none-any\r\n"
    os.environ["SOURCE_DATE_EPOCH"]="0" if edge and key=="W04" else "1609459200"
    try:
        if key in ("W01","W02"):
            from wheel.cli.pack import pack
            work=Path("input")
            (work/info).mkdir(parents=True)
            (work/"data.txt").write_bytes(payload)
            (work/info/"WHEEL").write_bytes(meta+(b"Build: 3\r\n" if edge and key=="W01" else b""))
            (work/info/"METADATA").write_bytes(b"Metadata-Version: 2.1\nName: demo\nVersion: 1.0\n")
            with contextlib.redirect_stdout(io.StringIO()):
                pack(str(work),".","3" if edge and key=="W02" else None)
            dest,=list(Path.cwd().glob("*.whl"))
            with zipfile.ZipFile(dest) as z:
                text=z.read(info+"/WHEEL").decode()
                headers=text.splitlines().count("Wheel-Version: 1.0")
                numbers=[s for s in text.splitlines() if s.startswith("Build:")]
                name="demo-1.0-"+("3-" if edge else "")+"py3-none-any.whl"
                ok=dest.name==name and headers==1 and numbers==(["Build: 3"] if edge else []) and z.read("data.txt")==payload
                return ok,f"{dest.name} | headers={headers} builds={len(numbers)}"
        if key in ("W03","W06"):
            fn="demo/part,1.txt" if key=="W03" and edge else "demo/part.txt"
            dest=("Demo" if key=="W06" and edge else "demo")+"-1.0-py3-none-any.whl"
            data={fn:payload,info+"/WHEEL":meta,info+"/METADATA":b"Metadata-Version: 2.1\nName: demo\nVersion: 1.0\n"}
            data[info+"/RECORD"]=record(data)
            with zipfile.ZipFile(dest,"w") as z:
                for k,v in data.items():z.writestr(k,v)
            with WheelFile(dest) as z:
                same=z.read(fn)==payload
                return same and z.record_path==info+"/RECORD",f"{z.record_path} | readback={same}"
        if key in ("W04","W05"):
            plat=("manylinux_2_17_x86_64.manylinux2014_x86_64" if edge and key=="W05" else "any")
            dest=f"demo-1.0-py3-none-{plat}.whl"
            Path("a.txt").write_bytes(payload)
            with WheelFile(dest,"w") as z:
                z.write("a.txt")
                parsed=z.parsed_filename.group("namever")
            with zipfile.ZipFile(dest) as z:
                year=z.getinfo("a.txt").date_time[0]
                return parsed=="demo-1.0" and z.read("a.txt")==payload and year>=1980,f"namever={parsed} year={year}"
        raise AssertionError("unknown case")
    except (WheelError,ValueError,KeyError) as exc:
        return False,type(exc).__name__+" "+str(exc).replace(str(Path.cwd()),"<cwd>")[:160]

if __name__=="__main__":
    ok,detail=probe(sys.argv[1],sys.argv[2]=="boundary")
    print(json.dumps({"meets":ok,"observation":detail},sort_keys=True))
