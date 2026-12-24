/*
 * Same ci0 grammar / instruction set. Replace mutually recursive host calls
 * with bounded XRAM continuation frames, since the 8051 hardware SP is 8 bit.
 * Direct calls always discover and compile argument expressions right to left.
 */
static void expression(int mode);
static void statements(int);
static int prec(const char *op) {
 if(!strcmp(op,"*")||!strcmp(op,"/")||!strcmp(op,"%"))return 3;
 if(!strcmp(op,"+")||!strcmp(op,"-"))return 2;
 if(!strcmp(op,"<")||!strcmp(op,">")||!strcmp(op,"<=")||!strcmp(op,">="))return 1;
 if(!strcmp(op,"==")||!strcmp(op,"!="))return 0;
 return -1;
}
static int opnum(const char *op){
 if(!strcmp(op,"*"))return MUL;if(!strcmp(op,"/"))return DIV;if(!strcmp(op,"%"))return MOD;
 if(!strcmp(op,"+"))return ADD;if(!strcmp(op,"-"))return SUB;
 if(!strcmp(op,"<"))return LT;if(!strcmp(op,">"))return GT;if(!strcmp(op,"<="))return LE;
 if(!strcmp(op,">="))return GE;if(!strcmp(op,"=="))return EQ;return NE;
}
typedef struct {int lo,hi,stage,tmp,op,at;unsigned char cnt,idx,lowest;int span[12];Name* fn;} Expr;
static Expr ef[24];static unsigned char ed;
static void pushE(int lo,int hi){
 Expr *p;if(ed>=24||lo>=hi)error("expression too complex or empty");p=ef+ed++;p->lo=lo;p->hi=hi;p->stage=0;p->lowest=0;
}
static void emitVar(int tok,int mode){
 Name *v=getNameFromAllTable(NM_VAR,Token[tok],1);int type=v->addrType==AD_STACK?(mode==VAL?SKV:SKR):(mode==VAL?MEM:REF);
 outInst2(PUSH,type,v->address);
}
static void expression(int mode){
 int i=tix,end,lev=0;int k,best,at,pr; Expr *p;
 (void)mode;
 for(;i<nToken;i++){
  if(!strcmp(Token[i],"("))lev++;
  else if(!strcmp(Token[i],")")){if(!lev)break;lev--;}
  else if(!lev&&(!strcmp(Token[i],";")||!strcmp(Token[i],",")||!strcmp(Token[i],"}")))break;
 }
 if(lev)error("unbalanced parentheses");
 end=i;ed=0;pushE(tix,end);
 while(ed){
  p=ef+ed-1;
  if(p->stage==1){p->stage=2;pushE(p->at+1,p->hi);continue;}
  if(p->stage==2){outInst(p->op);ed--;continue;}
  if(p->stage==3){outInst(MOV);ed--;continue;}
  if(p->stage==4){
   if(p->idx){p->idx--;k=p->idx+1<p->cnt?p->span[p->idx+1]-1:p->hi-1;pushE(p->span[p->idx],k);continue;}
   if(p->fn->address>0)outInst2(CALL,IMM,p->fn->address);
   else outInst2(CALL,STR,!strcmp(p->fn->name,"putstr")?-1:-2);
   outInst2(ADDSP,IMM,p->cnt);ed--;continue;
  }
  if(p->lo+1<p->hi && !strcmp(Token[p->lo+1],"=")){
   emitVar(p->lo,ADDR);p->stage=3;pushE(p->lo+2,p->hi);continue;
  }
  lev=0;at=-1;best=4;
  for(k=p->lo;k<p->hi;k++){
   if(!strcmp(Token[k],"("))lev++;else if(!strcmp(Token[k],")"))lev--;
   else if(!lev&&(pr=prec(Token[k]))>=0&&pr<=best){at=k;best=pr;}
  }
  if(at>=0){p->at=at;p->op=opnum(Token[at]);p->stage=1;pushE(p->lo,at);continue;}
  if(!strcmp(Token[p->lo],"(")&&!strcmp(Token[p->hi-1],")")){p->lo++;p->hi--;if(p->lo>=p->hi)error("empty parentheses");continue;}
  if(isAlpha(*Token[p->lo]) && p->hi>=p->lo+3 && !strcmp(Token[p->lo+1],"(") && !strcmp(Token[p->hi-1],")")){
   p->fn=getNameFromTable(0,NM_FUNC,Token[p->lo],1);p->cnt=0;lev=0;
   if(p->hi-1>p->lo+2){p->span[p->cnt++]=p->lo+2;
    for(k=p->lo+2;k<p->hi-1;k++){
     if(!strcmp(Token[k],"("))lev++;else if(!strcmp(Token[k],")"))lev--;
     else if(!lev&&!strcmp(Token[k],",")){if(p->cnt>=12)error("too many arguments");p->span[p->cnt++]=k+1;}
    }}
   p->idx=p->cnt;p->stage=4;continue;
  }
  if(p->hi!=p->lo+1)error("bad expression near %s",Token[p->lo]);
  if(isdigit(*Token[p->lo]))outInst2(PUSH,IMM,atol(Token[p->lo]));
  else if(*Token[p->lo]=='"')outInst2(PUSH,STR,p->lo);
  else if(isAlpha(*Token[p->lo]))emitVar(p->lo,VAL);else error("bad expression near %s",Token[p->lo]);
  ed--;
 }
 tix=end;
}
static char* typeSpecifier(void){if(!isTypeSpecifier())error("type expected: %s",Token[tix]);return Token[tix++];}
static char* varDeclarator(void){if(tix>=nToken||!isAlpha(*Token[tix]))error("identifier expected");return Token[tix++];}
static void variableDeclaration(int status){
 char *vt=typeSpecifier(),*vn;
 do{
  vn=varDeclarator();if(status==ST_FUNC){
   appendName(1,NM_VAR,vt,vn,AD_STACK,--baseSpace);if(is("=")){--tix;expression(VAL);}
  }else{appendName(0,NM_VAR,vt,vn,AD_DATA,ixData);DataSection[ixData++]=ispp("=")?Token[tix++]:"0";}
 }while(ispp(","));
}
enum{STMT,BLOCK,CLOSE_IF,CLOSE_ELSE,CLOSE_WHILE};
typedef struct {int op,a,b;} Cont;
static Cont ss[32];static unsigned char ns;
static void more(int op,int a,int b){if(ns>=32)error("statements too deep");ss[ns].op=op;ss[ns].a=a;ss[ns++].b=b;}
static void statements(int unused){
 int op,a,b;(void)unused;ns=0;more(STMT,0,0);
 while(ns){
  ns--;op=ss[ns].op;a=ss[ns].a;b=ss[ns].b;
  if(op==BLOCK){
   if(ispp("}"))continue;if(tix>=nToken)error("expected }");
   more(BLOCK,0,0);more(STMT,0,0);continue;
  }
  if(op==CLOSE_IF){
   if(ispp("else")){b=loc();outInst2(JMP,IMM,b);outInst2(LABEL,IMM,a);more(CLOSE_ELSE,b,0);more(STMT,0,0);}
   else outInst2(LABEL,IMM,a);
   continue;
  }
  if(op==CLOSE_ELSE){outInst2(LABEL,IMM,a);continue;}
  if(op==CLOSE_WHILE){outInst2(JMP,IMM,a);outInst2(LABEL,IMM,b);continue;}
  if(ispp(";"))continue;
  if(ispp("{")){while(tix<nToken&&isTypeSpecifier()){variableDeclaration(ST_FUNC);skip(";");}more(BLOCK,0,0);continue;}
  if(ispp("if")){skip("(");expression(VAL);skip(")");a=loc();outInst2(JZ,IMM,a);more(CLOSE_IF,a,0);more(STMT,0,0);continue;}
  if(ispp("while")){a=loc();outInst2(LABEL,IMM,a);skip("(");expression(VAL);skip(")");b=loc();outInst2(JZ,IMM,b);more(CLOSE_WHILE,a,b);more(STMT,0,0);continue;}
  if(ispp("return")){if(!is(";"))expression(VAL);skip(";");outInst(RET);continue;}
  expression(VAL);skip(";");
 }
}
