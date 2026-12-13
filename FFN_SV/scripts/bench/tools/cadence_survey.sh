#!/bin/sh
# cadence_survey.sh - READ-ONLY survey of the Cadence project folder.
# It only lists, fingerprints and searches files. It changes nothing.
# Run it from the top of the Cadence project folder:
#     sh cadence_survey.sh            (writes ~/ffn_survey.txt)
OUT=$HOME/ffn_survey.txt
exec > "$OUT" 2>&1
echo "== where: $(hostname)  $(pwd)  $(date)"

echo; echo "== 1. Chip drawings (GDS/OASIS = what the fab built from), newest first"
find . \( -iname '*.gds' -o -iname '*.gds.gz' -o -iname '*.gds2' -o -iname '*.oas' \) \
  -exec ls -l --time-style=+%Y-%m-%d_%H:%M {} + 2>/dev/null | sort -k6 -r

echo; echo "== 2. Netlists (gate-level .v) that mention asic_top"
for f in $(find . \( -name '*.v' -o -name '*.vg' -o -name '*.v.gz' \) -size +20k 2>/dev/null); do
  case $f in *.gz) c="zcat";; *) c="cat";; esac
  if $c "$f" | grep -q 'module asic_top'; then
    echo "-- $f  ($(ls -l --time-style=+%Y-%m-%d_%H:%M "$f" | awk '{print $6}'), $($c "$f" | wc -l) lines)"
    echo "   asic_top ports:"; $c "$f" | awk '/module asic_top/,/;/' | tr -s ' \n' ' ' | cut -c1-400; echo
    echo "   modules inside:"; $c "$f" | grep -o '^ *module [A-Za-z0-9_]*' | awk '{print $2}' | tr '\n' ' '; echo
    echo "   pad cells used (count):"; $c "$f" | grep -oE '^\s*P[A-Z0-9_]+ ' | sort | uniq -c | head -20
    echo "   lines that touch tck / uart_rxd:"; $c "$f" | grep -nE '\b(tck|uart_rxd|tms|tdi)\b' | head -12
  fi
done

echo; echo "== 3. RTL copies + fingerprints (compare with GitHub list)"
for n in asic_top main_top jtag_top jtag_tap jtag_debug_regs uart_rx uart_tx uart_wrapper uart_wrapper_tx top st1 8mac fp32_mul fp32_add; do
  find . -name "$n.sv" -o -name "$n.v" 2>/dev/null | while read f; do echo "$(md5sum "$f" | cut -c1-32)  $f"; done
done
echo "-- CLKS_PER_BIT settings found:"; grep -rn 'CLKS_PER_BIT' --include='*.sv' --include='*.v' . 2>/dev/null | grep -v '^\./.*netlist' | head -10

echo; echo "== 4. Sign-off reports (LVS = drawing matches netlist, DRC = drawing rules, timing)"
find . \( -iname '*lvs*' -o -iname '*drc*' -o -iname '*.rpt' -o -iname '*timing*' -o -iname '*.sdc' -o -iname '*pad*' -o -iname '*.io' -o -iname '*scan*def*' \) \
  -type f -exec ls -l --time-style=+%Y-%m-%d_%H:%M {} + 2>/dev/null | sort -k6 -r | head -60
echo "-- LVS verdict lines:"
find . -iname '*lvs*' -type f 2>/dev/null | head -20 | while read f; do grep -HiE 'CORRECT|INCORRECT|MATCH|MISMATCH|DISCREP' "$f" 2>/dev/null | head -3; done

echo; echo "== 5. Tool scripts/logs (show what was run and in what order)"
find . \( -name '*.tcl' -o -name '*.cmd' -o -name 'genus*.log*' -o -name 'innovus*.log*' \) -type f \
  -exec ls -l --time-style=+%Y-%m-%d_%H:%M {} + 2>/dev/null | sort -k6 -r | head -30

echo; echo "== 6. Virtuoso libraries (cds.lib)"; find . -maxdepth 3 -name 'cds.lib' -exec sh -c 'echo "-- $1"; cat "$1"' _ {} \; 2>/dev/null
echo; echo "== done"
