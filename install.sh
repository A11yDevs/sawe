#!/bin/sh
# Installs SAWE for this account, with its own Python and, if there is none, OPA. No sudo, no Homebrew, and nothing that is there is updated.
#
#   curl -fsSL https://raw.githubusercontent.com/A11yDevs/sawe/main/install.sh | sh
#   curl -fsSL https://raw.githubusercontent.com/A11yDevs/sawe/main/install.sh | sh -s -- --uninstall
#
# It installs the wheel of the last release, by its hash, that covers the ones of the dependencies. Instead of it, only one of: SAWE_WHEEL, with
# SAWE_WHEEL_SHA256, a wheel by its address or whole path; SAWE_REF, a commit, branch or tag, built here and checked by no hash; SAWE_SOURCE, a
# checkout, built the same way. SAWE_BIN: the folder of the commands.
# SAWE_NO_SETUP=1: do not go on to sawe-setup. What a person reads is in Portuguese. See docs/specs/1.4.0/especificacao-pacote.md.
set -eu
umask 022

UV=https://files.pythonhosted.org/packages
OPA=https://github.com/open-policy-agent/opa/releases/download/v1.23.2
RELEASE=https://github.com/A11yDevs/sawe/releases/download/v1.5.0/sawe_engine-1.5.0-py3-none-any.whl
RELEASE_SHA=2805be1f7a2f1a84ec78a0b9084d2dfc10bb6d49bd1d2d7236f2c9d810e93e9e

die() { echo "Parei: $*" >&2; exit 1; }

get() { # URL, or the whole path of a file here; FILE SHA256
  case $1 in
    /*) cp "$1" "$2" || die "não consegui ler $1" ;;
    *) curl -fsSL --retry 3 -o "$2" "$1" || die "não consegui baixar $1" ;;
  esac
  if command -v sha256sum >/dev/null 2>&1; then found=$(sha256sum "$2"); else found=$(shasum -a 256 "$2"); fi
  [ "${found%% *}" = "$3" ] || die "o que veio de $1 não é o esperado (SHA-256)"
}

# A link in the folder of the commands is of this script if it leads to the folder that it keeps.
ours() { [ -L "$1" ] && case $(readlink "$1") in "$app"/*) true ;; *) false ;; esac; }

# A path without what it has of "/" at its end.
plain() { one=$1; while case $one in */) true ;; *) false ;; esac; do one=${one%/}; done; echo "$one"; }

# Takes the links of this script out of every folder where it may have put them, but the ones that lead to $1.
unlinked() {
  { echo "$bin"; echo /opt/homebrew/bin; echo /usr/local/bin; echo "$HOME/.local/bin"; [ ! -f "$app/.sawe-install" ] || cat "$app/.sawe-install"; } |
    while IFS= read -r one; do
      for name in sawe sawe-setup opa; do
        if [ -n "$one" ] && ours "$one/$name"; then case $(readlink "$one/$name") in "${1:-none}"/*) ;; *) rm -f "$one/$name" || echo "Atenção: não consegui tirar $one/$name" ;; esac; fi
      done
    done
}

folder() {
  if [ -n "${SAWE_BIN:-}" ]; then echo "$SAWE_BIN"; return; fi
  # The panel of Orca looks in the first two, whatever the PATH is.
  for one in /opt/homebrew/bin /usr/local/bin; do
    if [ -d "$one" ] && [ -w "$one" ]; then echo "$one"; return; fi
  done
  echo "$HOME/.local/bin"
}

uninstall() {
  unlinked
  [ ! -f "$app/.sawe-install" ] || rm -rf "$app"
  echo "SAWE retirado. A configuração e o journal continuam onde estavam."
}

main() {
  case ${HOME:-} in /*) ;; *) die "HOME não é uma pasta" ;; esac
  data=${XDG_DATA_HOME:-$HOME/.local/share}
  case $data in /*) ;; *) die "XDG_DATA_HOME não é um caminho completo" ;; esac
  bin=$(folder)
  case $bin in /*) ;; *) die "SAWE_BIN não é um caminho completo" ;; esac
  # Written in one way only, because a link is told by how it is written.
  app=$(plain "$data")/sawe-engine bin=$(plain "$bin")
  [ $# -le 1 ] || die "opções demais. Só há --uninstall"
  case ${1:-} in
    "") ;;
    --uninstall) uninstall; return ;;
    *) die "opção desconhecida: $1. Só há --uninstall" ;;
  esac
  wheel=${SAWE_WHEEL:-} wheel_sha=${SAWE_WHEEL_SHA256:-}
  if [ -n "$wheel" ]; then
    case $wheel in /*.whl|https://*.whl) ;; *) die "SAWE_WHEEL não é um endereço https nem o caminho completo de uma wheel" ;; esac
    [ -n "${SAWE_WHEEL_SHA256:-}" ] || die "falta o SHA-256 da wheel, em SAWE_WHEEL_SHA256"
    [ -z "${SAWE_SOURCE:-}${SAWE_REF:-}" ] || die "SAWE_WHEEL não vai com SAWE_SOURCE nem com SAWE_REF"
  elif [ -n "${SAWE_WHEEL_SHA256:-}" ]; then die "SAWE_WHEEL_SHA256 sem SAWE_WHEEL: diga também qual é a wheel"
  elif [ -z "${SAWE_SOURCE:-}${SAWE_REF:-}" ]; then wheel=$RELEASE wheel_sha=$RELEASE_SHA
  fi
  for name in curl tar unzip; do command -v "$name" >/dev/null 2>&1 || die "falta o programa $name"; done
  if [ -e "$app" ] && [ ! -f "$app/.sawe-install" ]; then die "$app já existe, e não foi feita por este instalador"; fi
  for name in sawe sawe-setup; do
    if [ -e "$bin/$name" ] || [ -L "$bin/$name" ]; then ours "$bin/$name" || die "$bin/$name já existe, e não é deste instalador. Tire-o, ou diga outra pasta em SAWE_BIN"; fi
  done

  case $(uname -s)-$(uname -m) in
    Darwin-x86_64)
      uv=$UV/cc/44/25800c67dc2bfc113b878c51d46efb9de2db785315106197530caa393fdf/uv-0.14.0-py3-none-macosx_10_12_x86_64.whl
      uv_sha=278b26679b8213678e50c675d44fe374086ae4451c10503021fba1745af1317f
      opa=darwin_amd64 opa_sha=69ba51f90105339b3803f57a855d01f8db1480616cd2a35d5630c3063aac1358 ;;
    Darwin-arm64)
      uv=$UV/4f/b6/53273f03693939d28b735d44d37dadd578187efefab8f91e1b3fdfb5dbfe/uv-0.14.0-py3-none-macosx_11_0_arm64.whl
      uv_sha=facb765f1064d5831935155ff350e181a691aeb57671edac3df03e4fc19c43ee
      opa=darwin_arm64_static opa_sha=be2c309fcc165ff6a8b265ff04b5e96be8b7898c9e3f655542d3a40999479088 ;;
    Linux-x86_64)
      uv=$UV/82/2e/71128f4d8235d7d82560f0c9ab305f26880a2122e4402f464dff7aae14f1/uv-0.14.0-py3-none-manylinux2014_x86_64.manylinux_2_17_x86_64.whl
      uv_sha=db600d1278ae358b79cad74f956e1e147a9d234303dbf67c2749bb9f0446bb66
      opa=linux_amd64_static opa_sha=287fd4055e516c612d6beaf04d29413cdea2c3bcbac57d8e0b385f83ec025c5b ;;
    Linux-aarch64)
      uv=$UV/c3/9c/539451da25a0501c0512317f41678d73a97601e29693ea0737a4b3967c24/uv-0.14.0-py3-none-manylinux2014_aarch64.manylinux_2_17_aarch64.musllinux_1_1_aarch64.whl
      uv_sha=8e0f49f43a6b8dffa1101e53543e751f8ef2b89e2554b820dfd556bc4a4ae3c3
      opa=linux_arm64_static opa_sha=180f52928b6463ea98c00888bcc2b099cfe2a0bbe1ba167d30c3fe9a1ea050cb ;;
    *) die "não há pacote para $(uname -s) $(uname -m)" ;;
  esac

  mkdir -p "$app/versions" "$bin"
  [ -f "$app/.sawe-install" ] || : > "$app/.sawe-install"  # it says in which folder the links are
  new=$app/versions/$(date +%Y%m%d%H%M%S)-$$
  mkdir "$new" "$new/tmp"
  # Until the links lead to the new one, what was installed goes on working, and a failure leaves nothing behind.
  trap 'rm -rf "$new"' EXIT
  trap 'exit 1' HUP INT TERM

  echo "Baixando o SAWE..."
  if [ -n "$wheel" ]; then
    get "$wheel" "$new/tmp/${wheel##*/}" "$wheel_sha"
    wheel=$new/tmp/${wheel##*/}
    needs=$new/tmp/requirements.txt
    unzip -p "$wheel" sawe_orca/requirements.txt > "$needs" || die "a wheel não traz a lista das dependências"
  elif [ -n "${SAWE_SOURCE:-}" ]; then source=$SAWE_SOURCE; else
    curl -fsSL --retry 3 -o "$new/tmp/sawe.tar.gz" "https://github.com/A11yDevs/sawe/archive/$SAWE_REF.tar.gz" || die "não consegui baixar o SAWE"
    source=$new/tmp/source
    mkdir "$source"
    tar -xzf "$new/tmp/sawe.tar.gz" -C "$source" --strip-components 1
  fi
  [ -n "$wheel" ] || needs=$source/src/sawe_orca/requirements.txt
  get "$uv" "$new/tmp/uv.zip" "$uv_sha"
  unzip -q "$new/tmp/uv.zip" -d "$new/tmp/uv"
  uv=$(find "$new/tmp/uv" -type f -name uv)
  chmod +x "$uv"

  echo "Instalando com um Python próprio..."
  export UV_CACHE_DIR="$new/tmp/cache" UV_PYTHON_INSTALL_DIR="$new/python" UV_NO_CONFIG=1
  "$uv" venv -q --managed-python --python 3.13 "$new/venv" || die "não consegui instalar o Python"
  "$uv" pip install -q --python "$new/venv/bin/python" --only-binary :all: --require-hashes -r "$needs" || die "não consegui instalar as dependências"
  if [ -n "$wheel" ]; then
    # With the hash in the address, the environment keeps which wheel it was. The folder may have what an address has to escape.
    wheel=$("$new/venv/bin/python" -I -c 'import pathlib, sys; print(pathlib.Path(sys.argv[1]).as_uri())' "$wheel") || die "o Python não funciona aqui"
    "$uv" pip install -q --python "$new/venv/bin/python" --no-deps "sawe-engine @ $wheel#sha256=$wheel_sha" || die "não consegui instalar o SAWE"
  else
    "$uv" pip install -q --python "$new/venv/bin/python" --only-binary :all: --require-hashes -r "$source/packaging/build.txt" || die "não consegui instalar o que constrói o SAWE"
    "$uv" pip install -q --python "$new/venv/bin/python" --no-deps --no-build-isolation "$source" || die "não consegui instalar o SAWE"
    "$uv" pip uninstall -q --python "$new/venv/bin/python" setuptools
  fi

  # An OPA that is there is used, unless it is the one that this script brought before.
  there=$(command -v opa || true)
  brings=
  if [ -z "$there" ] || ours "$there" || ours "$bin/opa"; then
    get "$OPA/opa_$opa" "$new/venv/bin/opa" "$opa_sha"
    chmod +x "$new/venv/bin/opa"
    "$new/venv/bin/opa" version >/dev/null || die "o OPA não funciona aqui"
    brings=opa
  fi
  # The rules are the native part. With no configuration the answer is "blocked", and the check of the rules is what matters.
  XDG_CONFIG_HOME="$new/tmp/none" XDG_STATE_HOME="$new/tmp/none" "$new/venv/bin/sawe" host.diagnose@1 '{}' > "$new/tmp/told" || true
  grep -q '"check": "rules", "ok": true' "$new/tmp/told" || die "o que foi instalado não funciona aqui"
  rm -rf "$new/tmp"

  trap - EXIT
  for name in sawe sawe-setup $brings; do
    if { [ -e "$bin/$name" ] || [ -L "$bin/$name" ]; } && ! ours "$bin/$name"; then
      echo "Atenção: $bin/$name já existe, não é deste instalador e não foi trocado."
      continue
    fi
    ln -sfn "$new/venv/bin/$name" "$bin/$name"
  done
  unlinked "$new"
  echo "$bin" > "$app/.sawe-install"
  for old in "$app"/versions/*; do [ "$old" = "$new" ] || rm -rf "$old"; done

  echo "Instalado: $bin/sawe"
  case :$PATH: in *":$bin:"*) ;; *) echo "Atenção: $bin não está no PATH. Acrescente-a, e no plugin do Orca informe o caminho $bin/sawe." ;; esac
  command -v gh >/dev/null 2>&1 || echo "Falta o gh: https://cli.github.com. Depois, rode gh auth login."
  if [ -z "${SAWE_NO_SETUP:-}" ] && [ -t 1 ] && (: < /dev/tty) 2>/dev/null; then
    echo
    PATH="$bin:$PATH" "$bin/sawe-setup" < /dev/tty || echo "Quando resolver o que falta, rode: sawe-setup"
  else
    echo "Agora rode: sawe-setup"
  fi
}

main "$@"
