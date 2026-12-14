#!/bin/sh
# usage: run.sh RULES.metadata ROOT CMD
#   index を立て、新しい venv に pip install ROOT し、CMD を走らせる。それだけ。
#   走る pip は PATH 上の pip(環境変数 PIP で差し替え可)。venv 同梱の pip は使わない —
#   pip の版が答えを変えるので(remarks.markdown)、どの pip かを一箇所で決める。
#   SERVER=rb で server.rb(Ruby)を使う。server.py と同じ .metadata、同じバイト列の wheel を出す。
#   INSTALLER=uv で uv を、INSTALLER=poetry で poetry を使う(別実装)。poetry はプロジェクトが
#   要るので一時ディレクトリに pyproject.toml を作り、PyPI は外す(--priority=default)。
set -e
HERE=$(cd "$(dirname "$0")" && pwd); RULES=$1; ROOT=$2; CMD=$3
PORT=$((20000 + $$ % 10000)); VENV=$(mktemp -d)/venv; LOG=$(mktemp)
if [ "${SERVER:-py}" = rb ]; then ruby "$HERE/server.rb" $PORT "$RULES" "$LOG" & else python3 "$HERE/server.py" $PORT "$RULES" "$LOG" & fi; SRV=$!
trap 'kill $SRV 2>/dev/null' EXIT
sleep 1
python3 -m venv --without-pip "$VENV"
START=$(date +%s)
if [ "${INSTALLER:-pip}" = poetry ]; then
  PROJ=$(mktemp -d); ( cd "$PROJ" && poetry init -n -q --name proj --python '^3.9' \
    && poetry source add -q --priority=default local http://127.0.0.1:$PORT/simple/ \
    && poetry config -q virtualenvs.in-project true --local \
    && poetry add "$ROOT" 2>&1 | grep -iE 'error|because|range' | head -5 ) || true
  rm -rf "$VENV"; ln -s "$PROJ/.venv" "$VENV"
elif [ "${INSTALLER:-pip}" = uv ]; then
  uv pip install -q --python "$VENV/bin/python" --index-url http://127.0.0.1:$PORT/simple/ --no-cache "$ROOT" 2>&1 | grep -vi warning || true
else
  ${PIP:-pip} --python "$VENV/bin/python" install -q --index-url http://127.0.0.1:$PORT/simple/ --trusted-host 127.0.0.1 --no-cache-dir "$ROOT" 2>&1 | grep -E '^ERROR' || true
fi
echo "\$ ${INSTALLER:-pip} install $ROOT    # $(( $(date +%s) - START ))s, $(wc -l < "$LOG" | tr -d ' ') requests"
echo "\$ $CMD"
"$VENV/bin/$CMD" 2>/dev/null || echo "(not installed)"
