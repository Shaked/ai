#!/bin/bash
# Merge validated pull requests one at a time, each at the exact sha that was validated.
# usage: merge-at-sha.sh <prev_merge_sha or -> <n:sha> ...   (the dispatcher passes one pair per call)
# Config: $DISPATCHER_CONFIG, else ./.claude/dispatcher-board.json. Keys used:
#   repo (owner/name), deploy.workflowId, deploy.skipBuildSeconds (240), deploy.quietSeconds (300),
#   deploy.maxWaitSeconds (3600), deploy.threadsPath (pulls/{pr}/ccr/review_threads), acceptedRed.
# Unknown config keys and any key starting with "allow" are refused, as in poll.sh. GH: gh executable.
# Only the one merge call writes. Every other call is a GET. Stops at the first failure.
set -uo pipefail
GH=${GH:-gh}

read -r -d '' PYLIB <<'PY'
import json, os, sys
mode = sys.argv[1]
def load_cfg():
    path = os.environ.get("DISPATCHER_CONFIG") or "./.claude/dispatcher-board.json"
    with open(path) as f:
        return json.load(f)
KEYS = {"repo", "board", "ownerLogin", "ownerName", "dispatcherPrefix", "footer", "botPrefix", "botAllowed",
        "labels", "neverPick", "notBefore", "trackers", "ideas", "extraNever", "models", "childPrompt",
        "validator", "limits", "acceptedRed", "deploy", "productionCheck", "reply", "picker", "rulesDoc", "notify"}
SUB = {"labels": {"owner", "held", "parked", "task", "epic"}, "picker": {"command"},
       "deploy": {"workflowId", "skipBuildSeconds", "quietSeconds", "maxWaitSeconds", "threadsPath"}}
def bad_key(v):
    if isinstance(v, dict):
        for k, x in v.items():
            if str(k).lower().startswith("allow"):
                return k
            b = bad_key(x)
            if b:
                return b
    elif isinstance(v, list):
        for x in v:
            b = bad_key(x)
            if b:
                return b
    return None
if mode == "check":
    v = load_cfg()
    if not isinstance(v, dict):
        print("file"); sys.exit(1)
    b = bad_key(v)
    if b is None:
        b = next((k for k in v if k not in KEYS), None)
    if b is None:
        b = next((f"{k}.{s}" for k, known in SUB.items() if isinstance(v.get(k), dict) for s in v[k] if s not in known), None)
    if b is None and "notify" in v and v["notify"] not in ("label", "workflow", "none"):
        b = "notify"
    if b is not None:
        print(b if b != "" else '""'); sys.exit(1)
    sys.exit(0)
if mode == "cfg":
    v = load_cfg()
    for part in sys.argv[2].split("."):
        v = v.get(part) if isinstance(v, dict) else None
    print(sys.argv[3] if v is None else v)
    sys.exit(0)
dec, text, pos, docs = json.JSONDecoder(), sys.stdin.read(), 0, []
while text[pos:].strip():  # gh api --paginate prints one JSON document per page
    doc, pos = dec.raw_decode(text, pos)
    pos += len(text[pos:]) - len(text[pos:].lstrip())
    docs.append(doc)
d = docs[0]
if mode in ("incomplete", "bad"):
    latest = {}  # a re-run leaves older runs listed: keep only the newest run per check (app and name)
    for x in (x for doc in docs for x in doc["check_runs"]):
        k = ((x.get("app") or {}).get("id"), x["name"])
        if k not in latest or (x.get("id") or 0) >= (latest[k].get("id") or 0):
            latest[k] = x
    d = {"check_runs": list(latest.values())}
if mode == "field":
    for part in sys.argv[2].split("."):
        d = d[part]
    print(d)
elif mode == "open_threads":
    if not all(isinstance(doc, list) for doc in docs):
        sys.exit(1)
    d = [x for doc in docs for x in doc]
    if not all(isinstance(x, dict) and "resolved" in x for x in d):
        sys.exit(1)
    print(sum(1 for x in d if x["resolved"] is False))
elif mode == "incomplete":
    print(sum(1 for x in d["check_runs"] if x["status"] != "completed"))
elif mode == "bad":
    accepted = load_cfg().get("acceptedRed") or []
    def is_accepted(run):
        for a in accepted:
            name, concl = (a, None) if isinstance(a, str) else (a.get("name"), a.get("conclusion"))
            if run["name"] == name and (concl is None or run["conclusion"] == concl):
                return True
        return False
    good = ("success", "neutral", "skipped")
    print(", ".join(x["name"] for x in d["check_runs"] if x["status"] == "completed" and x["conclusion"] not in good and not is_accepted(x)))
elif mode == "deploy":
    if d["total_count"] == 0:
        print("none")
    else:
        r = d["workflow_runs"][0]
        print(r["conclusion"] if r["status"] == "completed" and r["conclusion"] else "pending")
PY

py(){ python3 -c "$PYLIB" "$@"; }

bad=$(py check 2>/dev/null) || { echo "STOP config ${bad:-file} refused"; exit 2; }
if ! REPO=$(py cfg repo "" 2>/dev/null) || [ -z "$REPO" ]; then echo "STOP no repo in the dispatcher config"; exit 2; fi
WF=$(py cfg deploy.workflowId "")
[ -z "$WF" ] && { echo "STOP no deploy.workflowId in the dispatcher config"; exit 2; }
SKIP=$(py cfg deploy.skipBuildSeconds 240)
QUIET=$(py cfg deploy.quietSeconds 300)
MAXWAIT=$(py cfg deploy.maxWaitSeconds 3600)
THREADS=$(py cfg deploy.threadsPath 'pulls/{pr}/ccr/review_threads')
for kv in "skipBuildSeconds:$SKIP" "quietSeconds:$QUIET" "maxWaitSeconds:$MAXWAIT"; do
  [[ ${kv#*:} =~ ^[0-9]+$ ]] || { echo "STOP deploy.${kv%%:*} must be a whole number of seconds, not ${kv#*:}"; exit 2; }
done
R=repos/$REPO

# Wait until the newest run of every check on a sha is complete, then report the failed ones.
# Returns 2 after 3 failed reads in a row, 1 on a red check or the wait cap.
waitci(){ local S=$1 start=$SECONDS c bad fails=0
  while :; do
    if c=$("$GH" api --paginate "$R/commits/$S/check-runs?per_page=100" | py incomplete 2>/dev/null); then
      fails=0; [ "$c" = 0 ] && break
    else
      fails=$((fails+1)); [ "$fails" -ge 3 ] && { echo "ci $S: cannot read checks"; return 2; }
      sleep 10; continue
    fi
    [ $((SECONDS-start)) -ge "$MAXWAIT" ] && { echo "wait: ci $S still running after $MAXWAIT s"; return 1; }
    sleep 45; done
  bad=$("$GH" api --paginate "$R/commits/$S/check-runs?per_page=100" | py bad 2>/dev/null) || { echo "ci $S: cannot read checks"; return 2; }
  echo "ci $S: ${bad:-green}"; [ -z "$bad" ]; }

# Merge when no pull request CI runs, so the deploy job gets a runner at once. Only runs created
# in the last hour count: GitHub keeps old runs listed as in_progress for good.
quiet(){ local t=0 q=0 st c since
  while [ "$t" -lt "$QUIET" ]; do q=0
    since=$(date -u -d '-60 min' +%FT%TZ 2>/dev/null || date -u -v-60M +%FT%TZ)
    for st in in_progress queued; do
      c=$("$GH" api "$R/actions/runs?event=pull_request&status=$st&created=>=$since&per_page=1" 2>/dev/null | py field total_count 2>/dev/null) || c=0
      q=$((q+c)); done
    [ "$q" = 0 ] && return 0; sleep 30; t=$((t+30)); done
  [ "$q" = 0 ] || echo "quiet: still $q pull request runs after $QUIET s, merging anyway"; }

# A merge the host skips building has no deploy run: after SKIP seconds without one, wait for main CI only.
waitdeploy(){ local S=$1 start=$SECONDS r
  while :; do
    r=$("$GH" api "$R/actions/workflows/$WF/runs?head_sha=$S&per_page=1" 2>/dev/null | py deploy 2>/dev/null) || r=pending
    case $r in
      none) if [ $((SECONDS-start)) -ge "$SKIP" ]; then echo "deploy $S: none (skipped build)"; waitci "$S"; return; fi;;
      success|failure|cancelled|timed_out|skipped|neutral|action_required|startup_failure|stale) break;;
    esac
    [ $((SECONDS-start)) -ge "$MAXWAIT" ] && { echo "wait: deploy $S still running after $MAXWAIT s"; return 1; }
    sleep 45; done
  echo "deploy $S: $r"; [ "$r" = success ] && waitci "$S"; }

prev=${1:-}; [ -z "$prev" ] && { echo "usage: merge-at-sha.sh <prev_merge_sha or -> <n:sha> ..."; exit 2; }; shift
[[ $prev == - || $prev =~ ^[0-9a-f]{40}$ ]] || { echo "STOP bad prev $prev"; exit 2; }
for pair in "$@"; do
  n=${pair%%:*}; sha=${pair#*:}
  [[ $n =~ ^[0-9]+$ && $sha =~ ^[0-9a-f]{40}$ ]] || { echo "STOP bad pair $pair"; exit 2; }
done
if [ "$prev" != - ]; then
  waitdeploy "$prev"; rc=$?
  [ "$rc" = 2 ] && { echo "STOP prev deploy unknown: could not read main CI"; exit 1; }
  [ "$rc" = 0 ] || { echo "STOP prev deploy not success"; exit 1; }
fi
for pair in "$@"; do
  n=${pair%%:*}; sha=${pair#*:}
  waitci "$sha"; rc=$?
  [ "$rc" = 2 ] && { echo "STOP $n cannot read checks"; exit 1; }
  [ "$rc" = 0 ] || { echo "STOP $n checks not green on $sha"; exit 1; }
  quiet
  # Read the head and the threads right before the merge call.
  head=$("$GH" api "$R/pulls/$n" | py field head.sha) || { echo "STOP $n cannot read the pull request"; exit 1; }
  th=$("$GH" api --paginate "$R/${THREADS//\{pr\}/$n}" | py open_threads) && [[ $th =~ ^[0-9]+$ ]] || { echo "STOP $n cannot read review threads"; exit 1; }
  [ "$head" != "$sha" ] && { echo "STOP $n head moved to $head"; exit 1; }
  [ "$th" != 0 ] && { echo "STOP $n has $th open threads"; exit 1; }
  out=$("$GH" api -X PUT "$R/pulls/$n/merge" -f merge_method=merge -f sha="$sha") || { echo "STOP $n merge refused"; exit 1; }
  m=$(echo "$out" | py field sha) || { echo "STOP $n merge refused"; exit 1; }
  echo "merged $n as $m"
  waitdeploy "$m"; rc=$?
  [ "$rc" = 2 ] && { echo "STOP after $n: deploy unknown: could not read main CI"; exit 1; }
  [ "$rc" = 0 ] || { echo "STOP after $n: deploy not success"; exit 1; }
done
echo ALL-DONE
