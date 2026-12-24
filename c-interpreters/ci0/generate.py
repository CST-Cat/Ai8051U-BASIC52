"""Generate the native port from pinned ci0.c without modifying the upstream checkout."""
from pathlib import Path
import re,hashlib
d=Path(__file__).resolve().parent;s=(d/'upstream/ci0.c').read_text(encoding='utf-8')
def rep(a,b):
 global s
 assert a in s,a
 s=s.replace(a,b)
def block(a,b,new):
 global s
 x=s.index(a); y=s.index(b,x); s=s[:x]+new+'\n'+s[y:]
block('#define SIZETOKEN','// 移植性',r'''
#include <setjmp.h>
#define SIZETOKEN 520
#define MAXLAB 160
#define MAXINST 1000
#define SOURCE 3072
#define MAXPOOL 4400
#define OPERATOR2 "== != <= >= |= += -= *= /= >> << ++ -- && || -> "
static char source[SOURCE],pool[MAXPOOL];
static char linebuf[256],buf[128],op2[4];
static unsigned srclen, freepool;
static char *Token[SIZETOKEN+3];
static int fToken,fTrace,fCode,nToken,tix,err;
typedef int32_t word;
static jmp_buf escape;
extern void outc(char);
int putchar(int c){if(c=='\n')outc('\r');outc((char)c);return c;}
static void say(const char *p){while(*p)putchar(*p++);}
static int error(const char *fmt,...){
 va_list args; say("error: ");va_start(args,fmt);vprintf(fmt,args);va_end(args);say("\n");
 err=1;longjmp(escape,1);return 1;
}
''')
rep('#include <setjmp.h>','#include <setjmp.h>\n#include <stdarg.h>')
block('    char linebuf[256]', '        for (char* p = linebuf;',r'''    const char *readp=srcfile;
    freepool=0;
    while(*readp) {
        int k=0;
        while(*readp && *readp!='\n') { if(k>=254)error("line too long");linebuf[k++]=*readp++; }
        if(*readp)readp++;
        linebuf[k]=linebuf[k+1]=0;''')
rep('|| isKanji(*p))','|| (p[1] && isKanji((unsigned char)*p)))')
rep('            for (int i = 0; i < p - pBgn; i++)','            if(p-pBgn>=sizeof(buf))error("token too long");\n            for (int i = 0; i < p - pBgn; i++)')
rep('Token[nToken++] = strdup(buf);','{unsigned need=strlen(buf)+1;if(freepool+need>MAXPOOL)error("token text full");Token[nToken++]=strcpy(pool+freepool,buf);freepool+=need;}')
rep('    fclose(fpSrc);','    Token[nToken]=Token[nToken+1]=Token[nToken+2]="";')
rep('SIZEGLOBAL     1000','SIZEGLOBAL     60');rep('SIZELOCAL      1000','SIZELOCAL      48')
rep('Name* GName[SIZEGLOBAL];','static Name gstore[SIZEGLOBAL], lstore[SIZELOCAL];\nName* GName[SIZEGLOBAL];')
block('    Name nm =','    return pNew;',r'''    Name* pNew;
    if (!nB && nGlobal<SIZEGLOBAL) GName[nGlobal]=pNew=gstore+nGlobal, nGlobal++;
    else if (nB && nLocal<SIZELOCAL) LName[nLocal]=pNew=lstore+nLocal, nLocal++;
    else error("symbol table full");
    pNew->type=type;pNew->dataType=dataType;pNew->name=name;pNew->addrType=addrType;pNew->address=addr;''')
rep('    int opcode;','    unsigned char opcode;');rep('    int type;\n    intptr_t val;', '    unsigned char type;\n    word val;')
rep('#define SIZEDATASECT    1000','#define SIZEDATASECT    SIZEGLOBAL')
rep('INSTRUCT Inst[1000]', 'INSTRUCT Inst[MAXINST]')
rep('return numLabel++;','if(numLabel>=MAXLAB)error("too many labels");return numLabel++;')
rep('return strcmp(Token[tix], s) == 0;', 'if(tix<0||tix>nToken)error("unexpected end"); return strcmp(Token[tix], s)==0;')
rep('    INSTRUCT inst = { opcode, type, val };\n    return memcpy(&Inst[nInst++], &inst, sizeof(inst));','    INSTRUCT *ip; if(nInst>=MAXINST)error("bytecode full");ip=Inst+nInst++;ip->opcode=opcode;ip->type=type;ip->val=val;return ip;')
rep('outInst2(PUSH, IMM, atoi(Token[tix++]));','outInst2(PUSH, IMM, atol(Token[tix++]));')
rep('outInst2(PUSH, STR, (intptr_t)Token[tix++]);','outInst2(PUSH, STR, tix++);')
rep('outInst2(FUNC, STR, (intptr_t)varName);','outInst2(FUNC, STR, tix-1);')
rep('outInst2(CALL, STR, (intptr_t)pName->name);','outInst2(CALL, STR, !strcmp(pName->name,"putstr") ? -1 : -2);')
rep('printf("%s", (const char*)pI->val);','printf("%s",pI->val<0?(pI->val==-1?"putstr":"putnum"):Token[(int)pI->val]);')
rep('if (ispp("=")) DataSection[ixData++] = Token[tix++];','DataSection[ixData++]=ispp("=")?Token[tix++]:"0";')
rep('int parser() {','int parser() { ixData=0;')
rep('#define MAXMEM 1000','#define MAXMEM 512')
rep('intptr_t location[1000];','static int location[MAXLAB];')
block('intptr_t getStr','    pos = 0;',r'''word execute(word param) {
    uint32_t steps=0; bp=0;''')
rep('mem[pos++] = atoi(DataSection[n]);','mem[pos++] = atol(DataSection[n]);')
rep('      if (fTrace) printInst','      if(++steps>1000000UL) error("VM instruction budget");\n      if (pc<0 || sp<pos || sp>MAXMEM) error("bad VM frame");\n      if (fTrace) printInst')
rep('            sp += val;', '            if (sp+val<=pos || sp+val>MAXMEM)error("VM frame overflow");\n            sp += val;')
rep('if (type == SKV) push(mem[bp + val]);','if((type==SKV || type==SKR)&&(bp+val<0||bp+val>=MAXMEM))error("bad VM local");\n            if (type == SKV) push(mem[bp + val]);')
rep('push(getStr((char*)val));','push(val);\n            else if(type==MEM)push(mem[(int)val]);\n            else if(type==REF)push(val);')
rep('            mem[addr] = val;', '            if(addr<0||addr>=MAXMEM)error("bad VM store");mem[addr]=val;')
rep('case DIV: mem', 'case DIV: if(!mem[sp])error("division by zero");mem')
rep('case MOD: mem', 'case MOD: if(!mem[sp])error("division by zero");mem')
block('                const char* fn =','                push(rtn);',r'''                if(val==-1){
                    char *p; int k, z;
                    if(mem[sp]<0 || mem[sp]>=nToken)error("invalid string");
                    p=Token[(int)mem[sp]];z=strlen(p);
                    if(z<2 || p[0]!='"' || p[z-1]!='"')error("string expected");
                    for(k=1;k<z-1;k++)putchar(p[k]);putchar('\n');rtn=z-1;
                }else rtn=printf("%ld\n",mem[sp]);''')
# VM values are explicit 32-bit signed; code indices and frame indices stay short.
rep('intptr_t','word')
rep('word baseSpace;', 'int baseSpace;');rep('word sp, bp, pc;', 'int sp,bp,pc;');rep('word pos;', 'int pos;')
rep('    word addr, rtn;','    word addr,rtn;')
# Original recursive-descent functions use per-call XDATA frames for large live locals.
# Save original argument spans; up to six nested calls, do not use hardware stack for array.
rep('void functionCall() {', 'static int fnD;static int argPos[6][12];\nvoid functionCall() __reentrant {')
rep('posParam[20],', '');rep('    char* name = Token[tix++];','    char* name = Token[tix++];\n    if(fnD>=6)error("nested calls too deep");fnD++;')
rep('        posParam[nParam] = tix;', '        if(nParam>=12)error("too many arguments");argPos[fnD-1][nParam] = tix;')
rep('tix = posParam[n];','tix = argPos[fnD-1][n];')
rep('    tix = ixNext;','    tix = ixNext; fnD--;')
for f in ('expression','statement','primaryExpression','mulExpression','addExpression','relationalExpression','equalityExpression','assign','compoundStatement','ifStatement','whileStatement'):
 s=re.sub(r'(\bvoid '+f+r'\([^)]*\))(?=\s*[;{])',r'\1 __reentrant',s)
rep('    int fMul = 0, fDiv = 0;', '    unsigned char fMul = 0, fDiv = 0;');rep('    int fAdd;', '    unsigned char fAdd;');rep('    int fLT=0, fGT=0, fLE=0;', '    unsigned char fLT=0,fGT=0,fLE=0;');rep('    int fEQ;', '    unsigned char fEQ;')
# Labels always fit 16 bits. Never put 32-bit parameters for parser labels on IRAM stack.
s=s.replace('word locBreak, word locContinue','int locBreak, int locContinue').replace('word locElse, locEnd','int locElse,locEnd').replace('word locExpr, locNext','int locExpr,locNext')
s=s[:s.index('int main(int argc')]
s+=r'''
static volatile word finalword;
static void write_dec(word n){
 unsigned long mag=(unsigned long)n;static char digits[11];unsigned char count=0;
 if(n<0){putchar('-');mag=0UL-mag;}
 do{digits[count++]='0'+mag%10;mag/=10;}while(mag);
 while(count)putchar(digits[--count]);putchar('\n');
}
static char input[255];static unsigned char inlen,lnbad,lastcr;
static void prompt(void){say("ci0> ");}
void ci_banner(void){say("ci0 / Ai8051U\n.new .list .run [arg] .code .token .trace .help\n");prompt();}
static void action(void){
 if(lnbad){say("error: input line too long\n");return;}
 input[inlen]=0;
 if(!strcmp(input,".new")){srclen=0;source[0]=0;return;}
 if(!strcmp(input,".list")){say(source);return;}
 if(!strcmp(input,".help")){say("Enter C source, .run [integer], .new, .list; .code .token .trace toggle.\n");return;}
 if(!strcmp(input,".code")){fCode=!fCode;return;}
 if(!strcmp(input,".trace")){fTrace=!fTrace;return;}
 if(!strcmp(input,".token")){fToken=!fToken;return;}
 if(!strncmp(input,".run",4)&&(input[4]==' '||!input[4])){
    word arg=atol(input+4),r;fnD=err=0;
    if(!setjmp(escape)){lex(source);parser();finalword=execute(arg);say("return ");write_dec(finalword);}return;
 }
 if(input[0]=='.'){say("error: unknown command\n");return;}
 if(inlen){
  if(srclen+inlen+1>=SOURCE){say("error: source full\n");return;}
  memcpy(source+srclen,input,inlen);srclen+=inlen;source[srclen++]='\n';source[srclen]=0;
 }
}
void ci_line(char c){
 if(c=='\r'||c=='\n'){if(c=='\n'&&lastcr){lastcr=0;return;}lastcr=(c=='\r');action();inlen=lnbad=0;prompt();}
 else{lastcr=0;if(c==8||c==127){if(inlen)inlen--;}else if(inlen<254)input[inlen++]=c;else lnbad=1;}
}
'''
s=re.sub(r'^void (expression|statement)\([^;]*?;', '',s,flags=re.M)
block('static int fnD;', 'void functionDefinition()', (d/'parser8051.inc').read_text())
s=s.replace('compoundStatement(0, 0);','statements(0);').replace('fnD=err=0','err=0')
s=re.sub(r'\b(sp|bp|pc)\b',lambda m:'vm_'+m[0],s)

# Preserve upstream debug format, avoiding generic-pointer vararg coercion on SDCC.
block('void printInst(', 'INSTRUCT* outInst2', r'''
static unsigned char write_mag(word n);
void printInst(int n, INSTRUCT* pI) {
    static word v;
    static unsigned char typ, op;
    v=pI->val; typ=pI->type;op=pI->opcode;
    write_mag(n);say(": ");say(OPCODE[op]);putchar(' ');
    if (typ != NIL) {
        say(TYPE[typ]);putchar(' ');
        if (typ == STR) {
            if(v==-1)say("putstr");
            else if(v==-2)say("putnum");
            else if(v>=0 && v<nToken)say(Token[(int)v]);
            else error("bad instruction string");
        }else write_mag(v);
    }
    putchar('\n');
}
''')
block('static void write_dec(', 'static char input', r'''
static unsigned char write_mag(word n){
 unsigned long mag=(unsigned long)n;static char digits[11];unsigned char count=0,total;
 if(n<0){putchar('-');mag=0UL-mag;}
 do{digits[count++]='0'+mag%10;mag/=10;}while(mag);
 total=count+(n<0);
 while(count)putchar(digits[--count]);return total;
}
static void write_dec(word n){write_mag(n);putchar('\n');}
''')
rep('if(!setjmp(escape)){lex(source);parser();finalword=execute(arg);', 'if(!setjmp(escape)){lex(source);parser();if(fTrace)say("************** execute *****************\\n");finalword=execute(arg);')
# A high, still finite, guest-instruction instruction budget allows original README fib20.
rep('if(++steps>1000000UL)', 'if(++steps>3000000UL)')
# Make the token trace correctly print generic strings as well.
rep('printf(strchr(";{}", *buf) != NULL ? "%s\\n" : "%s ", buf);','{say(buf);putchar(strchr(";{}", *buf)!=NULL?\'\\n\':\' \');}')
(d/'ci0_port.c').write_text(s,encoding='utf-8')
