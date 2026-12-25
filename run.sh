#!/bin/bash
# Runs the sample API and records the exact requests and responses shown in the article. Always stops the server.
cd "$(dirname "$0")"
if lsof -nP -tiTCP:8791 -sTCP:LISTEN >/dev/null 2>&1; then echo "port busy, stop"; exit 1; fi
python3 server.py & SP=$!
trap 'kill $SP 2>/dev/null; wait $SP 2>/dev/null; echo "server stopped (pid $SP)"' EXIT
sleep 1
B=http://127.0.0.1:8791
curl -s "$B/v1/nope" | grep -q '"not_found"' || { echo "not my server, stop"; exit 1; }
j(){ python3 -c "import sys,json;print(json.load(sys.stdin)['$1'])"; }
mkdir -p out; find out -type f -delete
step(){ n=$1; shift; args="$*"; echo "\$ curl ${args//$B/\$BASE}" > "out/$n.txt"; curl "$@" >> "out/$n.txt"; echo >> "out/$n.txt"; }
F="fields=price"; G="fields=price,updated_at"
step 01-record -s "$B/v1/products?limit=1"
step 02-page1 -s "$B/v1/products?limit=2&$F"
C1=$(curl -s "$B/v1/products?limit=2&$F" | j next_cursor)
step 03-run2 -s -X POST "$B/_demo/next-run"                                 # run 2 commits mid-fetch
step 04-page2-after-run2 -s "$B/v1/products?limit=2&$F&cursor=$C1"
C2=$(curl -s "$B/v1/products?limit=2&$F&cursor=$C1" | j next_cursor)
step 05-lastpage-run1 -s "$B/v1/products?limit=2&$F&cursor=$C2"
CH=$(curl -s "$B/v1/products?limit=2&$F&cursor=$C2" | j changes_cursor)
step 06-naive-1 -s "$B/v0/products/changes?updated_since=2026-12-21T09:00:12.481Z&limit=2&$G"
step 07-naive-2 -s "$B/v0/products/changes?updated_since=2026-12-21T15:00:07.114Z&limit=2&$G"
step 08-feed-1 -s "$B/v1/products/changes?cursor=$CH&limit=2&$G"
K1=$(curl -s "$B/v1/products/changes?cursor=$CH&limit=2&$G" | j next_cursor)
step 09-run3 -s -X POST "$B/_demo/next-run"                                 # run 3 commits mid-feed
step 10-feed-2-after-run3 -s "$B/v1/products/changes?cursor=$K1&limit=2&$G"
K2=$(curl -s "$B/v1/products/changes?cursor=$K1&limit=2&$G" | j next_cursor)
step 11-feed-next-sync -s "$B/v1/products/changes?cursor=$K2&limit=2&$G"
K3=$(curl -s "$B/v1/products/changes?cursor=$K2&limit=2&$G" | j next_cursor)
step 12-feed-idle -s "$B/v1/products/changes?cursor=$K3&limit=2&$G"
step 13-overlap -s "$B/v1/products/changes?updated_since=2026-12-21T20:55:00.000Z&$G"
step 14-expired -s -w '\nHTTP %{http_code}\n' "$B/v1/products?limit=2&$F&cursor=$C1"
step 15-changes-expired -s -w '\nHTTP %{http_code}\n' "$B/v1/products/changes?cursor=$CH&limit=2&$G"
