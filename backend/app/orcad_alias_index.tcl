# Lists the part aliases stored inside each package of the given Capture libraries, one tab-separated line each:
# library path, package, alias. Companion to orcad_index.tcl (package names only), which it leaves unchanged.
# Usage: tclsh orcad_alias_index.tcl <orDb dll> <output.tsv> <library.olb> ...
load [lindex $argv 0] DboTclWriteBasic
proc S {c} {return [DboTclHelper_sGetConstCharPtr $c]}
set s [DboTclHelper_sCreateSession]
set st [DboState]
set out [open [lindex $argv 1] w]
fconfigure $out -encoding utf-8
foreach f [lrange $argv 2 end] {
 set lib [$s GetLib [DboTclHelper_sMakeCString $f] $st]
 if {$lib == "NULL"} {continue}
 set pi [$lib NewPackagesIter $st]
 set p [$pi NextPackage $st]
 while {$p != "NULL"} {
  set name [DboTclHelper_sMakeCString]; $p GetName $name
  set ai [$lib NewPackageAliasesIter $name $st]
  set alias [DboTclHelper_sMakeCString]
  set as [$ai NextAlias $alias]
  while {[$as Failed] != 1} {
   puts $out "$f\t[S $name]\t[S $alias]"
   set as [$ai NextAlias $alias]
  }
  delete_DboLibPackageAliasesIter $ai
  set p [$pi NextPackage $st]
 }
 delete_DboLibPackagesIter $pi
 $s RemoveLib $lib
}
close $out
