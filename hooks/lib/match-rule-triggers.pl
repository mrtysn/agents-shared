#!/usr/bin/perl
# DESC: Print the rule-triggers.tsv rows that match one tool call, for show-rule-at-action.sh
#
# usage: match-rule-triggers.pl TRIGGERS_FILE TOOL AGENT_ID < fields
#
# stdin holds six values separated by NUL bytes: the call's command, file_path, content, url
# and to, then the command with its quoted strings blanked (the command-unquoted field; empty
# when it could not be built, and the raw command is used). One process reads every row, where
# the hook used to start two greps per row.
#
# A pattern is matched the way `grep -E` matched it: against each line of the value, so ^ and $
# anchor at line ends and `.` never crosses one. Every row's pattern must mean the same to perl
# and to grep -E; hooks/tests/run-match-rule-triggers.sh checks that, and refuses a backslash
# inside [...], which grep reads as a literal and perl as an escape.
#
# stdout: one line per matching row, in file order: id<TAB>mode
use strict;
use warnings;

my ($triggers, $tool, $agent) = @ARGV;
defined $agent or die "usage: match-rule-triggers.pl TRIGGERS_FILE TOOL AGENT_ID\n";

local $/;
my @values = split /\0/, scalar(<STDIN>) // '', -1;
push @values, '' while @values < 6;
s/\n+\z// for @values;    # a shell $(...) drops trailing newlines, and the rows were written for that
my %value;
@value{qw(command file_path content url to)} = @values[0 .. 4];
my $unquoted = $values[5] ne '' ? $values[5] : $value{command};

# The command with each newline inside a quoted string turned into a space: such a newline ends no
# command, and a row that skips balanced quotes has to see the string whole. Text whose quotes do not
# balance is returned as it is.
sub join_quoted {
    my ($text) = @_;
    my ($quote, $out) = ('', '');
    for my $token ($text =~ /\\.|./gs) {
        if ($quote eq '') { $quote = $token if $token eq '"' || $token eq "'" }
        elsif ($token eq $quote || ($quote eq "'" && substr($token, -1) eq "'")) { $quote = '' }
        elsif ($token eq "\n") { $token = ' ' }
        $out .= $token;
    }
    return $quote eq '' ? $out : $text;
}

sub matches {
    my ($pattern, $text) = @_;
    my $re = eval { no warnings; qr/$pattern/ };
    return 0 unless defined $re;    # grep failed on a bad pattern too, and the row did not fire
    # Line by line: a negated set such as [^;&|]* would cross a newline in one multi-line match.
    for my $line (split /\n/, $text, -1) {
        return 1 if $line =~ $re;
    }
    return 0;
}

open my $fh, '<', $triggers or exit 0;
$/ = "\n";
while (my $line = <$fh>) {
    chomp $line;
    my ($id, $tools, $field, $pattern, $exclude, $mode, $scope) = split /\t+/, $line;
    next if !defined $id || $id eq '' || $id =~ /^#/;
    next unless defined $mode;
    next unless matches("^(?:$tools)\$", $tool);
    next if defined $scope && $scope eq 'main' && $agent ne '';
    if ($field ne 'none') {
        (my $name = $field) =~ s/-unquoted\z//;
        my $raw = $value{$name} // '';
        next if $raw eq '';
        my $text = $field eq 'command-unquoted' ? $unquoted : $raw;
        next unless matches($pattern, $text) || ($name eq 'command' && matches($pattern, join_quoted($text)));
        next if $exclude ne '-' && matches($exclude, $raw);
    }
    print "$id\t$mode\n";
}
