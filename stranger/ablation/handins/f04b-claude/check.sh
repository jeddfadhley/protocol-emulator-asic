# Run from the top directory: bash stranger/f04b/check.sh   (at most 4 jobs at once)
export PYTHONDONTWRITEBYTECODE=1
if [ -z "$1" ]; then
  printf '%s\n' ex ff 1 2 3 4 5 6 7 8 9 10 11 12 13 14 | xargs -P 4 -n 1 bash "$0"
  exit
fi
H=stranger/f04b; P=.tmp/$1
{
  case $1 in
    ex) echo '[{"msg":{"addr":5,"data":[128]},"bits":12}]' > $P.json ;;
    ff) python3 -c 'import json
print(json.dumps([{"msg": {"addr": 15, "data": [255] * 15}, "bits": 124}] * 8))' > $P.json ;;
    *) python3 $H/check.py gen $1 $P.json ;;
  esac
  python3 stranger/kit/ablation_check.py stranger/kit/run_tx.py f04b $P.json --trace $P.txt > $P.log 2>&1
  grep -E "host rule|RULE|Error" $P.log
  S=$(sed -n 's/.*returned at clock \([0-9]*\).*/\1/p' $P.log)
  [ $1 = ex ] && python3 $H/check.py example $P.txt $S
  python3 $H/check.py dec $P.txt $P.json $S
  python3 $H/check.py slow $P.json 220
  [ $1 = ff ] && python3 $H/check.py slow $P.json 260
} 2>&1 | sed "s/^/[$1] /"
exit 0
