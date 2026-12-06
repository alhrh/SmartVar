import json, pathlib
# Independent authored benchmark, not mined GitHub or student submissions.
ops=[('total','0','var1 += item;'),('maximum','Integer.MIN_VALUE','var1 = Math.max(var1, item);'),('minimum','Integer.MAX_VALUE','var1 = Math.min(var1, item);'),('positiveCount','0','if (item > 0) var1++;'),('negativeCount','0','if (item < 0) var1++;'),('zeroCount','0','if (item == 0) var1++;'),('evenCount','0','if (item % 2 == 0) var1++;'),('oddCount','0','if (item % 2 != 0) var1++;'),('absoluteTotal','0','var1 += Math.abs(item);'),('last','0','var1 = item;')]
domains=['prices','weights','scores','durations','temperatures','distances','balances','quantities','heights','ages','speeds','ratings','readings','lengths','volumes']
rows=[]
for d in domains:
 for role,init,update in ops:
  ref=role+d[0].upper()+d[1:]; method=f'static int calculate(int[] {d}) {{\n int var1 = {init};\n for (int item : {d}) {{\n  {update}\n }}\n return var1;\n}}'; full='class Sample {\n'+method+'\n}'
  rows.append(dict(id=f'B{len(rows)+1:03}',source='authored synthetic benchmark',family=role,domain=d,reference=ref,C1='\n'.join(l for l in method.splitlines() if 'var1' in l),C2=method,C3=full))
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Regenerate the authored synthetic engineering benchmark.")
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=2)
