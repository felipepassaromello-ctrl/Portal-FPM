# Auxiliares da rotina da manhã

Usados pela sessão do Claude Code que roda a rotina (ver `ROUTINE.md`) para dividir a fila em lotes e analisar em
paralelo com subagentes. Ficam no repositório porque o servidor da sessão pode ser recriado e apagar o `/tmp`.

```bash
mkdir -p /tmp/rotina && cd /tmp/rotina
R=<raiz do repositório>/scripts
# notícias
python $R/routine.py queue --limit 400 > fila_full.txt
python3 $R/rotina/split.py fila_full.txt 50
for k in 1 2 3 4 5 6 7 8; do [ -f lote$k.txt ] && sed "s/K/$k/g; s#SCRIPTS#$R#" $R/rotina/prompt_lote.txt > p_$k.txt; done
# um subagente por lote: "Leia /tmp/rotina/p_K.txt e siga exatamente as instruções dele."
python3 -c "import json;print(json.dumps({'items':sum((json.load(open(f))['items'] for f in sorted(__import__('glob').glob('analises[0-9]*.json'))),[])}))" > analises_all.json
python $R/routine.py merge-analyses /tmp/rotina/analises_all.json
# documentos da CVM
python $R/routine.py cvm-queue > cvm_full.txt
python3 $R/rotina/splitcvm.py cvm_full.txt 40
for k in 1 2 3; do [ -f cvmlote$k.txt ] && sed "s/K/$k/g; s#SCRIPTS#$R#" $R/rotina/prompt_cvm.txt > pc_$k.txt; done
python $R/routine.py merge-cvm /tmp/rotina/cvm1.json
```
