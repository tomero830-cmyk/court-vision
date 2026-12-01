#!/bin/bash
# Court Vision – מוריד את דוח הפציעות האחרון מ-Eurohoops ומפרק אותו לסטטוס לכל שחקן.
# שימוש (במק): ./fetch_injury.sh   → data/injury/eurohoops_round<N>.html + data/injury/status_round<N>.csv
cd "$(dirname "$0")"
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/120 Safari/537.36'
URL=$(curl -s -m 30 -A "$UA" 'https://www.eurohoops.net/en/?s=injury+report+round' \
  | grep -oE 'https://www.eurohoops.net/en/euroleague/[0-9]+/injury-report-round-[0-9]+[^"]*' \
  | sort -u | awk -F'round-' '{split($2,a,"-"); print a[1]" "$0}' | sort -n | tail -1 | cut -d' ' -f2)
[ -z "$URL" ] && { echo "no injury report found"; exit 1; }
N=$(echo "$URL" | grep -oE 'round-[0-9]+' | grep -oE '[0-9]+')
mkdir -p data/injury
curl -s -m 30 -A "$UA" -o "data/injury/eurohoops_round$N.html" "$URL"
echo "round $N: $URL"
.venv/bin/python injury_report.py "data/injury/eurohoops_round$N.html" "$N"
.venv/bin/python injury_details.py "$N" > /dev/null
