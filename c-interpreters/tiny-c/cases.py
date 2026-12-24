from pathlib import Path
def cases():
 r=Path(__file__).resolve().parent
 def p(n,line,s):return n,[line],(' '+s if line.startswith(('pn ','char c','int a','int v','if(')) else ''.join(' '+d for d in s) if line.startswith('int k') else s)+'\r\n\r\nDONE \r\n\r\n'
 def exact(n,line,text):return n,[line],text+'\r\n\r\nDONE \r\n\r\n'
 def e(n,line,k):return n,[line],'!'+str(k)+' '
 def prog(n,ls,out):return n,[':new',*['+'+t for t in ls],':run'],out+'\r\n\r\nDONE \r\n\r\n'
 orig=(r/'upstream/SamplePrograms/whileTest.tc').read_text().splitlines()
 cases=[
 p('integer-multiply','pn 6*7','42'),p('precedence','pn 1+2*3','7'),p('grouped','pn ((1+2)*3)','9'),
 p('signed-div','pn -7/2','-3'),p('positive-remainder','pn 7%3','1'),p('signed-char','char c;c=255;pn c','-1'),
 p('int-wraparound','pn 300*200','-5536'),p('signed-min-display','pn 32767+1','-32768'),
 p('inclusive-upper-subscript','int a(3);a(3)=17;pn a(3)','17'),p('array','int a(2);a(0)=12;a(2)=7;pn a(0)+a(2)','19'),
 p('while','int k;k=0;while(k<4)[pn k;k=k+1]','0123'),p('if-else','if(0) pn 2;else pn 3','3'),
 p('equality','pn 0 == 0','1'),p('inequality','pn 17!=16','1'),p('relational','pn 3<9','1'),
 p('signed-int-variable','int v;v=300;pn v','300'),p('character-output','pc 65','A'),p('string-output','ps "HISTORIC"','HISTORIC'),
 p('output-cross-63-report','ps "'+'a'*79+'"','a'*79),
 exact('manual-section-3.6-addition','pn 7+11',' 18'),
 exact('manual-pn-return-count','int k;k=pn(-32768);pn k',' -32768 7'),
 exact('manual-ps-return-count','int k;k=ps("TEST");pn k','TEST 4'),
 exact('manual-pl-return-count','int k;k=pl("HI");pn k','\r\nHI 2'),
 exact('manual-gc-whole-line','int c;c=gc;pn c\rCAT',' 67'),
 exact('manual-gn-signed-line','int n;n=gn;pn n\r-27',' -27'),
 e('unknown-symbol','pn nosuch',26),e('array-out-of-bounds','int a(2);pn a(3)',6),
 e('unsupported-disk','MC 3',24),e('unsupported-monitor','MC 10',24),
 p('recovery-after-error','pn 19+4','23'),
 prog('recursive-factorial',['fact int n [if(n<2)return 1;return n*fact(n-1)]','main [pn fact 5]'],' 120'),
 prog('global-and-main',['int x','main [x=90;ps "G";pn x]'],'G 90'),
 prog("Gibson-whileTest-original",[l.expandtabs(4) for l in orig if not l.startswith('//')],' 1 2 3 4 5 6 7 8 9'),
 ]
 manual=r/'upstream/manual-figure-1-1-random.tc'
 if manual.is_file():
  cases.insert(25,prog('manual-Figure-1-1-1976-random',manual.read_text().splitlines()+['main [pn random(1,100)]'],' 26'))
 return cases

def test(out,expected):
 if expected.startswith('!'):return out.startswith('\r\n\r\nDONE '+expected[1:]) and out.endswith('\r\n\r\n')
 return out==expected
