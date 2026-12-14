#!/bin/sh
# 全プログラムを順に走らせる。審査員用。
HERE=$(cd "$(dirname "$0")" && pwd)
run() { echo; echo "## $1"; "$HERE/run.sh" "$HERE/$1" "$2" "$3"; }
run hello.metadata          hello           hello
run factorial.metadata      fact_5          fact
run mul.metadata            mul_3_5         mul
run fib.metadata            fib_oiiiii      fib
run multiple_of_5.metadata  multiple_of_5   multiple
run sat.metadata            sat             sat
run no_answer.metadata      mul_3_5         mul
