#!/bin/sh
# build_env.sh REPO COMMIT_CANDIDATO SAIDA_NOVA
# Builds the v0.9.0 base wheel (27c7ec2), the v1.1.0 one (03fb488), the v1.3.0 one (8d95060), which is the last
# that executes something, the v1.4.0 one (0b61578), which records only by name, and the candidate wheel, each installed in its own clean venv with pytest. Stdout prints only shell export lines;
# stderr logs build output, setuptools version and the SHA-256 of the wheels.
# umask 022 and tar --no-same-permissions keep file modes deterministic.
set -eu
umask 022

repo=$1
candidate=$2
out=$3
py=${PYTHON:-python3}

mkdir "$out"
"$py" -m venv "$out/build"
"$out/build/bin/pip" -q install build >&2

one() {
  name=$1
  rev=$2
  mkdir "$out/$name"
  git -C "$repo" archive -o "$out/$name.tar" "$rev"
  tar --no-same-permissions -xf "$out/$name.tar" -C "$out/$name"
  (
    cd "$out/$name"
    SOURCE_DATE_EPOCH=$(git -C "$repo" log -1 --format=%ct "$rev") \
      "$out/build/bin/python" -m build -q --wheel -o "$out/$name-dist" >&2
  )
  "$py" -m venv "$out/$name-venv"
  "$out/$name-venv/bin/pip" -q install "$out/$name-dist"/*.whl pytest >&2
  "$py" -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest(), sys.argv[1])' "$out/$name-dist"/*.whl >&2
}

one base 27c7ec24a68c409512c40f3db9b70baf032e422d
one previous 03fb488be79c9e40a0a56f916b62561a3beee327
one last 8d950602bebe98b58ec1d26be35ba8984803d718
one named 0b61578fb8c9b812a9f659321c6519286f6f001c
one candidate "$candidate"

echo "export SAWE_COMPAT_BASE_PYTHON=$out/base-venv/bin/python SAWE_COMPAT_BASE_TREE=$out/base"
echo "export SAWE_COMPAT_PREVIOUS_PYTHON=$out/previous-venv/bin/python SAWE_COMPAT_PREVIOUS_TREE=$out/previous"
echo "export SAWE_COMPAT_LAST_PYTHON=$out/last-venv/bin/python SAWE_COMPAT_LAST_TREE=$out/last"
echo "export SAWE_COMPAT_NAMED_PYTHON=$out/named-venv/bin/python SAWE_COMPAT_NAMED_TREE=$out/named"
echo "export SAWE_COMPAT_CANDIDATE_PYTHON=$out/candidate-venv/bin/python SAWE_COMPAT_CANDIDATE_TREE=$out/candidate"
