import ctypes, os, subprocess, sys, tempfile, pathlib
def sonde(data, res):
    k = ctypes.windll.kernel32; pg = pathlib.Path(res)/"pgsql"/"bin"; post = str(pg/"postgres.exe"); L=[]
    n = ctypes.c_uint32(0); L.append(f"identite python: {k.GetCurrentPackageFamilyName(ctypes.byref(n), None)}")
    L.append(f"admin: {ctypes.windll.shell32.IsUserAnAdmin()}")
    ident = "import ctypes;n=ctypes.c_uint32(0);print(ctypes.windll.kernel32.GetCurrentPackageFamilyName(ctypes.byref(n),None))"
    py = sys.executable
    def go(nom, a, **kw):
        try:
            p = subprocess.run(a, capture_output=True, text=True, errors="replace", timeout=90, **kw)
            L.append(f"[{nom}] code {p.returncode} | {p.stdout.strip()[-300:]} | {p.stderr.strip()[-400:]}")
        except Exception as e: L.append(f"[{nom}] {e!r}")
    go("postgres direct", [post, "-V"])
    go("postgres par cmd", f'cmd.exe /c ""{post}" -V"')
    go("python direct", [py, "-I", "-c", ident])
    go("python par cmd", f'cmd.exe /c ""{py}" -I -c "{ident}""')
    go("cmd voit le fichier", f'cmd.exe /c dir "{pg}\\postgres.exe"')
    go("groupes", ["whoami", "/groups", "/fo", "csv", "/nh"])
    go("acl", ["icacls", post])
    for r in ("1", None):
        e = dict(os.environ); e.pop("PG_RESTRICT_EXEC", None)
        if r: e["PG_RESTRICT_EXEC"] = r
        go(f"initdb restrict={r}", [str(pg/"initdb.exe"), "-D", tempfile.mkdtemp(dir=data), "-U", "postgres", "-A", "trust", "-E", "UTF8", "--locale=C"], env=e)
    (pathlib.Path(data)/"logs").mkdir(exist_ok=True); (pathlib.Path(data)/"logs"/"sonde.txt").write_text("\n".join(L), encoding="utf-8")
