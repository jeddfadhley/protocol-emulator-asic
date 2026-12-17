#!/bin/sh
# Build the certificate tools at the pinned versions of PRENOTE-2026-12-16.md.
# Usage: formal/certificates/tools.sh DIR      (then: . DIR/env.sh)
# Needs: git, cmake, a C/C++ compiler, clang (lrat_isa is LLVM IR), Rust (cargo),
# Boost iostreams (lrat_isa). Bitwuzla is optional: without it rIC3 builds a stub
# for its word-level engines, which these runs do not use. Builds with -j${TOOLS_JOBS:-2}.
# On a conda shell, unset CC CXX CFLAGS CXXFLAGS CPPFLAGS LDFLAGS first.
set -e
J=${TOOLS_JOBS:-2}
stamp() { echo "[tools $(date -u +%H:%M:%S)] $*"; }
here0=$(cd "$(dirname "$0")" && pwd)
D=$1; [ -n "$D" ] || { echo "usage: $0 DIR"; exit 2; }
mkdir -p "$D"; D=$(cd "$D" && pwd); cd "$D"
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=url.https://github.com/.insteadOf GIT_CONFIG_VALUE_0=git@github.com:
pin() { [ -d "$1" ] || git clone -q "$2" "$1"; git -C "$1" checkout -q "$3"; }
# Certificate producer (untrusted): rIC3 1.5.2
pin rIC3 https://github.com/gipsyh/rIC3 7d3c9378704b9266bd35bda4dfc535bb7d170e2d
git -C rIC3 submodule update --init deps/cadical-rs/cadical deps/kissat-rs/kissat
# pad theorem P (PRENOTE-P): counterexample traces over every input of the model
# (rIC3 1.5.2 writes only the simplified model's; aigsim needs all). rIC3 is
# not trusted: aigsim replays every trace.
here=$here0
if [ "${RIC3_FULL_TRACE:-1}" = 1 ]; then git -C rIC3 apply --check "$here/ric3-full-trace.patch" 2>/dev/null && git -C rIC3 apply "$here/ric3-full-trace.patch"; fi
stamp rIC3
( cd rIC3 && cargo build --release -j $J )
# Witness checker: Certifaiger 10.4.1, with the AIGER tools, CaDiCaL and lrat-trim
stamp certifaiger
pin certifaiger https://github.com/Froleyks/certifaiger b540f0c595f07fc4e66c2f7e12de9ad97ce56888
( cd certifaiger && cmake -DCMAKE_BUILD_TYPE=Release -B build -DCHECK=ON -DSAT=cadical -DPROOF=lrat-trim \
    -DCADICAL_GIT_TAG=952ed0dffa7d38e0b4334732465c24c4aa0c7237 \
    -DLRAT_TRIM_GIT_TAG=423194927df747528d5b7364806b5b77b2660c12 \
  && cmake --build build --parallel $J && cmake --install build --prefix . )
# Verified LRAT checker (pass criterion): cake_lpr, CakeML, x64 or ARMv8
stamp cake_lpr
pin cake_lpr https://github.com/tanyongkiam/cake_lpr 2f20b1486c7c22d9e78417c6e956004b3f0bf1f2
( cd cake_lpr && make cake_lpr )
# Second verified LRAT checker (information): lrat_isa, Isabelle-LLVM
stamp lrat_isa
pin lrat_isa https://github.com/lammich/lrat_isa 99b832b501f473f7890f20b99755b5ace86eae48
BOOST=$(brew --prefix boost 2>/dev/null || echo /usr)
LLCXX=$(command -v clang++ || echo c++)   # the checker is LLVM IR: needs clang
# information only: a build that fails or exceeds 30 min leaves LRAT_ISA unset
TO=$(command -v timeout > /dev/null && echo "timeout 1800" || true)
( cd lrat_isa/code && $TO "$LLCXX" -std=c++20 -O2 -w -I"$BOOST/include" main.cpp lrat_isa_export.ll lib_isabelle_llvm.cpp \
    -L"$BOOST/lib" -lboost_iostreams -o lrat_isa ) || stamp "lrat_isa build failed (information only)"
cat > env.sh <<EOS
export CERT_BIN=$D/certifaiger/bin CAKE_LPR=$D/cake_lpr/cake_lpr LRAT_ISA=$D/lrat_isa/code/lrat_isa RIC3=$D/rIC3/target/release/ric3
EOS
echo "tools built; now: . $D/env.sh"
