"""Portable runner. No imports from historical experiment directories."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from .plan import prepare
from .metrics import evaluate


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def freeze(source, out, *, preview=False):
    plan = read(source)
    job = prepare(plan)
    if preview:
        if plan.get("version") != 1 or not plan.get("layout"):
            raise ValueError("preview requires a version 1 layout")
        job["preview"] = True
    snapshot(out,job,{"input.json":source})


def close_snapshot(preview,recipe,out):
    from .closure_plan import validate_recipe
    previous=check(preview)
    if previous.get("stage")!="preview" or previous.get("warnings"):
        raise ValueError("requires a healthy preview")
    roles=read(preview/"input.json")["layout"].get("required")
    if not roles:
        raise ValueError("closure requires named preview parts")
    validate_recipe(read(recipe),roles)
    snapshot(out,dict(closure=True,roles=roles),{"recipe.json":recipe,
        "source.f3d":preview/"layout.f3d", "input.json":preview/"input.json"})


def snapshot(out,job,files):
    from .preflight import preflight
    preflight(Path(__file__).parent)
    out.mkdir(parents=True, exist_ok=False)
    package = out / "rc_cad"
    package.mkdir()
    for p in Path(__file__).parent.glob("*.py"):
        compile(p.read_bytes(), p.name, "exec")
        shutil.copyfile(p, package / p.name)
    for name,path in files.items():
        shutil.copyfile(path,out/name)
    (out / "job.json").write_text(json.dumps(job, indent=2))
    manifest = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in out.rglob("*") if p.is_file()}

    script = """def run(_context):
    import importlib.util, sys, uuid, traceback
    from pathlib import Path
    out = Path(%r)
    name = 'rc_cad_' + uuid.uuid4().hex
    spec = importlib.util.spec_from_file_location(name, out/'rc_cad'/'__init__.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        importlib.import_module(name+'.runner').execute(out)
    except Exception:
        (out/'exception.txt').write_text(traceback.format_exc(), encoding='utf8')
        raise
    finally:
        for key in list(sys.modules):
            if key==name or key.startswith(name+'.'):
                sys.modules.pop(key, None)
""" % str(out.resolve())
    (out / "run.py").write_text(script, encoding="utf8")
    manifest["run.py"] = hashlib.sha256((out/"run.py").read_bytes()).hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))


def check(out):
    for name, digest in read(out/"manifest.json").items():
        if hashlib.sha256((out/name).read_bytes()).hexdigest() != digest:
            raise ValueError("snapshot changed: " + name)
    result = read(out/"results.json")
    job=read(out/"job.json")
    if job.get("section_edit"):
        from .section_plan import plan, verify
        spec=read(out/'intent.json')
        if job['plan']!=plan(spec):
            raise ValueError('section plan mismatch')
        verify(out,spec,result)
        return result
    if job.get("rail_link") == "P":
        record = result.get("linkage", {})
        expected = {(s,k) for s in job["profiles"] for k in ("Lower","Upper","Side")}
        pairs = record.get("pairs", [])
        if (record.get("lofts_before_link") != 0 or len(pairs) != len(expected)
                or result.get("reopened_links") != len(expected)
                or {(p["station"],p["rail"]) for p in pairs} != expected):
            raise ValueError("incomplete rail linkage")
    if job.get("closure"):
        from .closure_plan import validate_recipe,check_solid
        recipe=validate_recipe(read(out/"recipe.json"),job["roles"])
        if result.get("stage")!="closed" or result.get("warnings"):
            raise ValueError(result.get("error","closure incomplete"))
        for key in ("before","bodies"):
            check_solid(result[key],recipe["output"])
        for file in ("layout.f3d","view.png","plan.png","front.png","side.png","projection.json"):
            if not (out/file).stat().st_size:
                raise ValueError("empty closure file: "+file)
        return result
    if job.get("preview"):
        if result.get("stage") != "preview" or not result.get("bodies"):
            raise ValueError("preview incomplete, see results.json")
        for file in ("layout.f3d", "view.png", "side.png", "plan.png", "front.png"):
            if not (out/file).stat().st_size:
                raise ValueError("empty preview file: " + file)
        plan=read(out/"input.json")
        if "required" in plan["layout"]:
            from .airframe import check_roles
            check_roles(plan["layout"]["required"],[b["name"] for b in result["bodies"]])
        return result
    if result.get("stage") != "complete":
        raise RuntimeError(result.get("error", result["stage"]))
    job = read(out/"job.json")
    plan = read(out/"input.json")
    expected_job = prepare(plan)
    if "rail_link" not in job and "rail_link" not in plan:  # pre-v10 snapshot
        expected_job.pop("rail_link", None)
        expected_job.pop("rail_controls", None)
    if job != expected_job or result["ids"] != job["ids"]:
        raise ValueError("job mismatch")
    if job.get('version') in (5,6,7):
        from .hull_metrics import check_hull
        check_hull(out,job,result)
        return result
    if job.get('version')==4:
        from .complex_plan import check_complex
        check_complex(out,job,result)
        return result
    if job.get('version')==3:
        from .audit import check_transition
        check_transition(out,job,result)
        return result
    if job.get('version')==2:
        from .split_metrics import check_split
        check_split(out,job,result)
        return result
    if "layout" in plan and (not result.get("layout") or not (out/"layout.f3d").stat().st_size):
        raise ValueError("missing layout")
    for kind, field in [("skin","metrics"), ("edited","edit_metrics")]:
        if not (out/(kind+".f3d")).stat().st_size:
            raise ValueError(kind)
        if evaluate(job, read(out/(kind+".json")), kind=="edited") != result[field]:
            raise ValueError("mismatched measurements")
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["validate","freeze","run","check","preview","close","section-plan","section-edit"])
    p.add_argument("path", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--client", type=Path, default=Path.home()/".codex/skills/fusion-aircraft-nurbs/scripts/fusion_mcp.py")
    p.add_argument("--recipe",type=Path)
    p.add_argument("--source",type=Path)
    args = p.parse_args()
    if (args.action=="section-edit") != bool(args.source):
        p.error("--source required only for section-edit")
    if args.action=="section-plan":
        from .section_plan import plan
        print(json.dumps(plan(read(args.path)),indent=2,ensure_ascii=False))
        return
    if (args.action=="close") != bool(args.recipe):
        p.error("--recipe required only for close")
    if args.action == "validate":
        print(prepare(read(args.path))["ids"])
        return
    out = args.path if args.action == "check" else args.out
    if not out:
        p.error("--out must be a new folder")
    if args.action != "check":
        if args.action=="section-edit":
            from .section_plan import plan
            snapshot(out,dict(section_edit=True,plan=plan(read(args.path))),
                     {'intent.json':args.path,'source.f3d':args.source})
        elif args.action=="close":
            close_snapshot(args.path,args.recipe,out)
        else:
            freeze(args.path, out, preview=args.action == "preview")
        if args.action == "freeze":
            return
        for action, extra in [("tools",[]), ("execute",[str((out/"run.py").resolve())])]:
            command = [sys.executable, str(args.client), "--timeout","360", action, *extra]
            with (out/(action+".txt")).open("wb") as log:
                subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    try:
        result=check(out)
    except ValueError as exc:
        # An expected geometry rejection is an unsuccessful command, not a traceback.
        if (out/'results.json').is_file():
            state=read(out/'results.json')
            if state.get('stage')=='section-edit' and state.get('status')=='rejected':
                failures=state['checks'][-1]
                p.exit(1, f"Rejected step {failures['index']} [{', '.join(failures['errors'])}] {out/'results.json'}\n")
        raise
    if result["stage"]=="section-edit":
        print(result["status"],out/"layout.f3d")
        return
    if result["stage"] == "preview":
        print("Visual review only. No fit or edit verdict.", out/"view.png")
        return
    if result["stage"]=="closed":
        print(result["bodies"])
        return
    metrics=result["metrics"]
    print(metrics.get("silhouette",metrics))


if __name__ == "__main__":
    main()
