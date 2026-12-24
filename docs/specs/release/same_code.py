"""same_code.py WHEEL_A WHEEL_B : os arquivos dos pacotes são os mesmos, byte a byte, nas duas wheels?

Serve à candidata contra a main de onde saiu e, depois, à 1.0.0 contra a candidata pilotada (D-RC-6).
De *.dist-info só podem diferir METADATA (versão e README) e RECORD (os SHAs); dependências e Python têm de ser iguais.
"""
import email, sys, zipfile


def read(path):
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    code = {n: b for n, b in files.items() if ".dist-info/" not in n}
    info = {n.split(".dist-info/", 1)[1]: b for n, b in files.items() if ".dist-info/" in n}
    return code, info


(a, ia), (b, ib) = map(read, sys.argv[1:3])
bad = [f"só numa das wheels: {n}" for n in sorted(set(a) ^ set(b))] + [f"difere: {n}" for n in sorted(set(a) & set(b)) if a[n] != b[n]]
bad += [f"dist-info difere: {n}" for n in sorted(set(ia) | set(ib)) if n not in ("METADATA", "RECORD") and ia.get(n) != ib.get(n)]
ma, mb = (email.message_from_bytes(i["METADATA"]) for i in (ia, ib))
bad += [f"METADATA difere: {k}" for k in ("Name", "Requires-Python", "Requires-Dist", "Provides-Extra") if ma.get_all(k) != mb.get_all(k)]
print(f"{ma['Version']} x {mb['Version']}: {len(a)} arquivos de pacote")
print("\n".join(bad) or "código idêntico")
sys.exit(bool(bad))
