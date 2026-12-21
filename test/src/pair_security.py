"""Run from LLMP3 with the isolated test cluster started. Never copy secrets from the zip."""
from pathlib import Path
import tempfile, hashlib, zipfile, shutil, subprocess, sys, os, secrets

root = Path.cwd()
archive = root.parent / "LLMP3.zip"
out = root / "test/evidence/paired"
out.mkdir(parents=True,exist_ok=True)
for version in ("archive", "conversation"):
    if os.getenv("ONLY_PAIR") and version != os.getenv("ONLY_PAIR"): continue
    with tempfile.TemporaryDirectory() as work:
        base = Path(work).resolve()
        if version == "archive":
            with zipfile.ZipFile(archive) as z:
                for name in z.namelist():
                    if name.startswith("LLMP3/backend/") and name.endswith(".py") and "/tests/" not in name:
                        target = base / name.removeprefix("LLMP3/")
                        assert target.resolve().is_relative_to(base)
                        target.parent.mkdir(parents=True,exist_ok=True)
                        target.write_bytes(z.read(name))
        else:
            shutil.copytree(root/"backend",base/"backend",ignore=shutil.ignore_patterns("tests","__pycache__"))
        digest = hashlib.sha256()
        for path in sorted((base/"backend").rglob("*.py")):
            digest.update(str(path.relative_to(base)).encode()+path.read_bytes())
        print(version, digest.hexdigest(),flush=True)
        for folder in ("07","08"):
            (base/"test/evidence"/folder).mkdir(parents=True)
        for filename in ("test_chapter10_api.py","test_adapter_contract.py","test_security_controls.py","test_pair_controls.py"):
            shutil.copy(root/"test/src"/filename,base)
        for filename in ("conftest.py","test_config.py"):
            shutil.copy(root/"backend/tests"/filename,base)
        env = {k:v for k,v in os.environ.items() if not k.startswith("APP_") and k!="PYTHONPATH"}
        env.update(APP_ENV="testing",APP_SECRET_KEY=secrets.token_hex(32),APP_LLM_MODE="simulated",
                   APP_FRONTEND_ORIGIN="https://localhost:8443",APP_API_ORIGIN="https://localhost:9443",
                   CONTROL_TEST="1",PAIR=version)
        if version=="conversation":
            env["APP_CHAT_MODE"]="conversation"
        runner = """import pytest,sys,pathlib
from backend import workshop_admin
workshop_admin.ROOT=pathlib.Path(sys.argv[1])
raise SystemExit(pytest.main(sys.argv[2:]))"""
        extra = os.environ.get("PAIR_EXTRA") == "1"
        suffix = "-extra" if extra else ""
        result = subprocess.run([sys.executable,"-c",runner,str(root),"-q","--tb=line",
            "--junitxml="+str(out/(version+suffix+".xml")), "test_chapter10_api.py","test_config.py",
            "test_security_controls.py::test_bound_text","test_security_controls.py::test_bound_ids",
            "test_security_controls.py::test_binding_lifecycle","test_pair_controls.py",
            "-k","intro_" if extra else "not intro_ and not T06_03 and not adjoining and not independent_apps and not precedence"],
            env=env,cwd=base)
        for report in (base/"test/evidence").rglob("*.json"):
            shutil.copy(report,out/(version+"-"+report.name))
        print(version, result.returncode,flush=True)
