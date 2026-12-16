#!/bin/zsh -f
# The heartbeat's power check: check-run-power.zsh <state-dir>
# Prints the low-battery warning once per discharge below 30%, and otherwise nothing.
# <state-dir>/battery-warned records that the warning went out.
state=${1:?usage: check-run-power.zsh <state-dir>}
flag=$state/battery-warned
(( $+commands[pmset] )) || exit 0
report=$(pmset -g batt)
[[ $report =~ '([0-9]+)%' ]] || exit 0
level=$match[1]
if [[ $report == *"'Battery Power'"* ]] && (( level < 30 )); then
  [[ -e $flag ]] && exit 0
  print "Mac on battery at $level%: the run stops if it sleeps"
  : > $flag
else
  rm -f ${flag:A}
fi
