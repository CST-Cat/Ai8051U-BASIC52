"""Port original DDJ listings to an explicitly resumable 8051/XDATA call stack.
Original recursive-descent production bodies + control-flow statements are retained;
the transformations replace native recursive calls, not the guest language.
"""
from pathlib import Path
import re
p=Path(__file__).resolve().parent
def raw(name):return (p/'upstream'/name).read_text()
def strip(s):return re.sub(r'/\*.*?\*/','',s,flags=re.S)
def fun(s,n):
 m=re.search(r'\n(?:void|int)?\s*\b'+n+r'\([^;{}]*\)\s*\{',s)
 if not m:raise ValueError(n)
 pos=m.end();i=pos;d=1
 while d:
  c=s[i];i+=1
  if c in "'\"":
   while i<len(s):
    t=s[i];i+=1
    if t=='\\':i+=1;continue
    if t==c:break
  elif c=='{':d+=1
  elif c=='}':d-=1
 return s[pos:i-1]
pa=strip(raw('parser.c'));st=strip(raw('littlec.c'));io=strip(raw('lclib.c'))
defs={}
def use(name,locals,body=None,src=None):
 fields={}; 
 for typ,ids in locals:
  for i in ids.split():
   k=i.split('[')[0];fields[k]=typ+' '+i+';'
 defs[name]=(fields,body if body is not None else fun(src,name))
def ev(n,extra,bdy=None):use(n,[('I*','value')]+extra,bdy,pa)
ev('eval_exp',[])
ev('eval_exp0',[('struct var_type*','slot'),('char*','save')],'''if(token_type==IDENTIFIER && (slot=lookupvar(token))!=0) {
 save=tokstart; get_token(); if(*token=='='){get_token();eval_exp0(value);slot->value=*value;return;}
 prog=save;get_token();} eval_exp1(value);''')
for n,extra in [('eval_exp1',[('I','partial_value'),('char','op')]),('eval_exp2',[('I','partial_value'),('char','op')]),('eval_exp3',[('I','partial_value t'),('char','op')]),('eval_exp4',[('char','op')]),('eval_exp5',[])]:
 b=fun(pa,n);b=re.sub(r'^\s*(?:register\s+)?(?:int|char)\s+[a-z_, ]+;', '',b,count=1)
 b=re.sub(r'^\s*(?:register\s+)?(?:int|char)\s+[a-z_, ]+;', '',b,count=1)
 b=b.replace('if(strchr(relops, op))','if(op>=LT && op<=NE)').replace('case \'/\':','case \'/\': if(!partial_value)sntx_err(DIVZERO);').replace('case \'%\':','case \'%\': if(!partial_value)sntx_err(DIVZERO);')
 ev(n,extra,b)
b=fun(pa,'atom').replace('int i;','').replace('(*intern_func[i].p)();','0; library(value,i);').replace('atoi(token)','(I)(U)atol(token)').replace("case DELIMITER:", "case DELIMITER:").replace("    return;\n  default:", "    else if(*token!=')')sntx_err(SYNTAX);\n    return;\n  default:")
ev('atom',[('I','i')],b)
use('call',[('char*','loc temp'),('I','lvartemp')],'''
loc=find_func(token);if(!loc)sntx_err(FUNC_UNDEF);
lvartemp=lvartos;get_args();temp=prog;
if(functos>=FUNC_CALLS)sntx_err(NEST_FUNC);call_stack[functos++]=lvartemp;prog=loc;get_params();
ret_value=0;returning=0;interp_block();if(!returning)ret_value=0;returning=0;
prog=temp;lvartos=call_stack[--functos];''')
use('get_args',[('I','value count temp[NUM_PARAMS]')],'''
count=0;par('(');get_token();if(*token==')')return;putback();
do {if(count>=NUM_PARAMS)sntx_err(PARAM_ERR);eval_exp(&value);temp[count++]=value;get_token();}while(*token==',');
if(*token!=')')sntx_err(PAREN_EXPECTED);
while(count){if(lvartos>=NUM_LOCAL_VARS)sntx_err(TOO_MANY_LVARS);local_var_stack[lvartos].var_name[0]=0;local_var_stack[lvartos].var_type=ARG;local_var_stack[lvartos++].value=temp[--count];}''')
b=fun(st,'interp_block').replace('int value;','').replace('char block = 0;','block=0;').replace("else return;", "else return;").replace('exit(0);','longjmp(e_buf,2);').replace('} while (tok != FINISHED && block);','else_default_marker } while (tok != FINISHED && block && !returning);')
b=b.replace('else_default_marker','');use('interp_block',[('I','value'),('B','block')],b)
use('func_ret',[('I','value')],fun(st,'func_ret').replace('int value;','').replace('ret_value = value;','ret_value=value;returning=1;'))
for n,extra in [('exec_if',[]),('exec_do',[('char*','temp')]),('exec_while',[('char*','temp')]),('exec_for',[('char*','temp temp2'),('I','brace')])]:
 b=fun(st,n)
 b=re.sub(r'^\s*int cond;', '',b);b=re.sub(r'^\s*char \*temp(?:, \*temp2)?;', '',b);b=re.sub(r'^\s*int brace\s*;', '',b)
 b=b.replace('interp_block();','{interp_block();if(returning)return;}')
 b=b.replace('while(brace) {','while(brace) {').replace("if(*token=='(') brace++;", "if(tok==FINISHED)sntx_err(PAREN_EXPECTED);if(*token=='(') brace++;")
 use(n,[('I','cond')]+extra,b)
use('library',[('I*','dest'),('I','which i')],'''
par('(');
if(which==0||which==4){par(')');if(which==4)*dest=inputnum();else {*dest=(unsigned char)lc_get();lc_out((char)*dest);}return;}
if(which==2||which==3){get_token();if(token_type==STRING){say(token);if(which==2)cr();else lc_out(' ');par(')');*dest=0;return;}if(which==2)sntx_err(NOT_TEMP);putback();}
eval_exp(&i);par(')');if(which==1){lc_out((char)i);*dest=i;}else{number(i);lc_out(' ');*dest=0;}''')
symbols=list(defs);enum='enum methods{'+','.join('M_'+n for n in symbols)+'};\n'
h=enum
for n,(f,_) in defs.items():h+='struct L_'+n+'{'+(''.join(f.values()) or 'B dummy;')+'};\n'
h+='struct frame{U prev;B method,pc;union{'+''.join('struct L_'+n+' '+n+';'for n in symbols)+'}l;};\n'
h+='static const B framesz[]={'+','.join('offsetof(struct frame,l)+sizeof(struct L_'+n+')'for n in symbols)+'};\n'
h+='''#define ARENA_SIZE 5500
static X union {struct frame alignment;B bytes[ARENA_SIZE];}arena;
static X struct frame *fr;static U nextfr,offset;
static void push(B m){U n=nextfr;if(n+framesz[m]>ARENA_SIZE)sntx_err(RESOURCE);fr=(X struct frame*)(arena.bytes+n);fr->prev=offset;offset=n;nextfr=n+framesz[m];fr->method=m;fr->pc=0;}
static void dispatch(void){I *desttmp;I argtmp; nextfr=0;offset=0;push(M_call);
dispatch: if(++steps>=3500000UL)sntx_err(STEPLIMIT);switch(fr->method){
'''
lexpat=r'(?:"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_]\w*)'
for n,(fields,b) in defs.items():
 def field(m):
  t=m[0]
  if t in fields and not (m.start() and (b[m.start()-1]=='.' or b[max(0,m.start()-2):m.start()]=='->')):return 'fr->l.'+n+'.'+t
  return t
 b=re.sub(lexpat,field,b)
 b=re.sub(r'\breturn\s*;','goto done;',b)
 k=0;labels=[]
 def sub(m):
  global k
  t=m[1];params=m[2].strip()
  k+=1;label='l_'+n+'_'+str(k);labels.append(label)
  if t=='library':ptr,i=params.split(',');prep='desttmp='+ptr+';argtmp='+i+';';post='fr->l.library.dest=desttmp;fr->l.library.which=argtmp;'
  elif params:prep='desttmp='+params+';';post='fr->l.'+t+'.value=desttmp;'
  else:prep=post=''
  return '{'+prep+'fr->pc='+str(k)+';push(M_'+t+');'+post+'goto dispatch;'+label+':;}'
 b=re.sub(r'\b('+'|'.join(symbols)+r')\(([^;()]*)\)\s*;',sub,b)
 h+='case M_'+n+':switch(fr->pc){'+''.join('case '+str(i)+':goto '+l+';'for i,l in enumerate(labels,1))+'}'+b+'\ngoto done;\n'
h+='''}sntx_err(SYNTAX);
done:nextfr=offset;if(!nextfr)return;offset=fr->prev;fr=(X struct frame*)(arena.bytes+offset);goto dispatch;}\n'''
stub=(p/'engine-head.inc').read_text();lexer=(p/'lex.inc').read_text();tail=(p/'shell.inc').read_text()
(p/'little-port.c').write_text(stub+'\n'+lexer+'\n'+h+'\n'+tail,encoding='ascii')
