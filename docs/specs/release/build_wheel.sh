#!/bin/sh
# build_wheel.sh REPO COMMIT SAIDA_NOVA : a wheel da candidata, construída duas vezes de `git archive`, com um só SHA-256.
# umask 022 e --no-same-permissions: os modos dos arquivos entram no SHA. O setuptools é fixado pelo mesmo motivo:
# a versão dele fica escrita dentro da wheel. SETUPTOOLS=outra muda a versão.
set -eu; umask 022; repo=$1; commit=$(git -C "$1" rev-parse "$2^{commit}"); out=$3; py=${PYTHON:-python3}
mkdir "$out"; "$py" -m venv "$out/build"; "$out/build/bin/pip" -q install 'build>=1.2,<2'
echo "setuptools==${SETUPTOOLS:=84.2.1}" > "$out/constraint.txt"
SOURCE_DATE_EPOCH=$(git -C "$repo" log -1 --format=%ct "$commit"); PIP_CONSTRAINT=$out/constraint.txt
export SOURCE_DATE_EPOCH PIP_CONSTRAINT
for i in 1 2; do
  mkdir "$out/src$i"; git -C "$repo" archive -o "$out/src$i.tar" "$commit"
  tar --no-same-permissions -xf "$out/src$i.tar" -C "$out/src$i"
  (cd "$out/src$i" && "$out/build/bin/python" -m build -q --wheel -o "$out/dist$i")
done
"$py" - "$commit" "$SOURCE_DATE_EPOCH" "$SETUPTOOLS" "$out"/dist1/*.whl "$out"/dist2/*.whl <<'PY'
import hashlib, platform, sys
commit, epoch, tools, *wheels = sys.argv[1:]
shas = [hashlib.sha256(open(w, "rb").read()).hexdigest() for w in wheels]
print(f"commit {commit}\nepoch {epoch}\nsetuptools {tools}\npython {platform.python_version()} {platform.system()} {platform.machine()}")
print(f"wheel {wheels[0]}\nsha256 {shas[0]}\nreproducible {shas[0] == shas[1]}")
sys.exit(shas[0] != shas[1])
PY
