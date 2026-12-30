#!/bin/zsh
# DESC: Tests for the trip part of jobs/rule-failure-survey: recheck runs first and its matches are announced
# Run: scripts/tests/test-rule-failure-survey.zsh
# The survey runs from a copy in a made-up repo with stub counters; osascript is replaced by a
# function, so no notification is raised.
set -u

repo=${0:A:h:h:h}
folder=$(mktemp -d)
folder=${folder:A}
trap 'rm -rf "${folder:?}"' EXIT
failed=0

mkdir -p $folder/repo/jobs/rule-failure-survey/scripts $folder/repo/scripts $folder/state
git -C $folder/repo init -q
survey=$folder/repo/jobs/rule-failure-survey/scripts/rule-failure-survey.zsh
cp $repo/jobs/rule-failure-survey/scripts/rule-failure-survey.zsh $survey

stubs=$folder/repo/scripts
print -r -- 'print("{\"calls\": {\"hand-rolled\": 0}}")' > $stubs/count-hand-rolled-transcript-parsers.py
print -r -- 'print("commit requests: 0 in 0 sessions")' > $stubs/count-manual-commit-requests.py
print -r -- 'print("{\"reference_hits\": []}")' > $stubs/find-invisible-output-claims.py
print -r -- 'print("{}")' > $stubs/count-quality-signals.py
print -r -- '' > $stubs/report-skill-group-use.py
cat > $stubs/record-unfixed-trip <<'STUB'
#!/bin/zsh -f
print -r -- "$1" >> $CALLS
case $1 in
    recheck) [[ -z ${RECHECK_FAILS:-} ]] || { print -u2 "record-unfixed-trip: recheck could not read the prompts"; exit 1 } ;;
    counts) print -r -- $COUNTS ;;
esac
STUB
chmod +x $stubs/record-unfixed-trip

run() {  # <counts JSON> [recheck fails]; sets code, out, calls, notices
    : > $folder/calls
    : > $folder/notices
    out=$(CALLS=$folder/calls NOTICES=$folder/notices COUNTS=$1 RECHECK_FAILS=${2:-} XDG_STATE_HOME=$folder/state \
        zsh -f -c 'function /usr/bin/osascript { print -r -- "${@[-2]}|${@[-1]}" >> $NOTICES }; source "$1"' - $survey 2>&1)
    code=$?
    calls=$(<$folder/calls)
    notices=$(<$folder/notices)
}

check() {  # <name> <test...>
    local name=$1
    shift
    if eval "$@"; then
        print "ok   $name"
    else
        print "FAIL $name: exit $code, calls '${calls//$'\n'/ }', notices '$notices', output: $out"
        failed=1
    fi
}

run '{"open":0,"repeated":0,"after_fix":0,"maybe":2}'
check "recheck runs before the counts" '[[ $calls == $'\''recheck\ncounts'\'' ]]'
check "a match alone is announced" '[[ $notices == "Unfixed agent trips|0 open, 0 met more than once, 0 back after a fix, 2 may be back. /fix-it-at-its-source list" ]]'

run '{"open":1,"repeated":0,"after_fix":0,"maybe":0}'
check "open trips without a match say nothing of one" '[[ $notices == "Unfixed agent trips|1 open, 0 met more than once, 0 back after a fix. /fix-it-at-its-source list" ]]'

run '{"open":0,"repeated":0,"after_fix":0,"maybe":0}'
check "nothing waiting, no notice" '[[ $code == 0 && -z $notices ]]'

run '{"open":0,"repeated":0,"after_fix":0,"maybe":0}' yes
check "a failed recheck ends the job with its text" '[[ $code != 0 && $out == *"could not read the prompts"* ]]'

exit $failed
