/* Board port of Herbert Schildt's Little C (Dr. Dobb's, August 1989).
 * Original four listings are preserved under upstream/. Adaptation in port.py. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <stddef.h>
#include <setjmp.h>
#ifdef __SDCC
#define X __xdata
#else
#define X
#endif
typedef int16_t I;
typedef uint8_t B;
typedef uint16_t U;
#define NUM_FUNC 100
#define NUM_GLOBAL_VARS 100
#define NUM_LOCAL_VARS 200
#define NUM_PARAMS 31
#define FUNC_CALLS 31
#define ID_LEN 31
#define PROG_SIZE 10000
enum tok_types {DELIMITER, IDENTIFIER, NUMBER, KEYWORD,TEMP,STRING,BLOCK};
enum tokens {ARG,CHAR,INT,IF,ELSE,FOR,DO,WHILE,SWITCH,RETURN,EOL,FINISHED,END};
enum double_ops {LT=1,LE,GT,GE,EQ,NE};
enum error_msg {SYNTAX,UNBAL_PARENS,NO_EXP,EQUALS_EXPECTED,NOT_VAR,PARAM_ERR,SEMI_EXPECTED,UNBAL_BRACES,FUNC_UNDEF,TYPE_EXPECTED,NEST_FUNC,RET_NOCALL,PAREN_EXPECTED,WHILE_EXPECTED,QUOTE_EXPECTED,NOT_TEMP,TOO_MANY_LVARS,DIVZERO,RESOURCE,TOKLONG,STEPLIMIT};
static X char source[PROG_SIZE],token[80];
char *p_buf=source,*prog;
static X struct var_type { char var_name[ID_LEN+1]; B var_type; I value;} global_vars[NUM_GLOBAL_VARS],local_var_stack[NUM_LOCAL_VARS];
static X struct func_type { char func_name[ID_LEN+1]; char *loc;} func_table[NUM_FUNC];
struct commands { char command[8]; char tok; };
static const struct commands table[]={{"if",IF},{"else",ELSE},{"for",FOR},{"do",DO},{"while",WHILE},{"char",CHAR},{"int",INT},{"return",RETURN},{"end",END},{"",END}};
static X B call_stack[FUNC_CALLS],functos,func_index,gvar_index,lvartos,returning;
static X char token_type,tok;
static X I ret_value;
static X jmp_buf e_buf;
static unsigned long steps;
extern void lc_out(char);
extern char lc_get(void);
static void say(const char *s){while(*s)lc_out(*s++);}
static void cr(void){lc_out('\r');lc_out('\n');}
static void number(I v){char s[6];B k=0;U w=(U)v;if(v<0){lc_out('-');w=0u-w;}do{s[k++]='0'+w%10;w/=10;}while(w);while(k)lc_out(s[--k]);}
static const char* const errors[]={"syntax","unbalanced parentheses","missing expression","expected =","unknown variable","argument count","expected ;","unbalanced braces","unknown function","expected type","call depth","return outside function","expected parentheses","expected while","expected quote","expected string","local table full","division by zero","resource limit","token too long","step limit"};
void sntx_err(int e){char *p=source;U line=1;while(p<prog && *p){if(*p++=='\n')line++;}say("error: ");say(errors[e]);say(" (line ");number(line);say(")");cr();longjmp(e_buf,1);}
int get_token(void);void putback(void);int look_up(char *);int iswhite(char);int isdelim(char);
static struct var_type *lookupvar(char *s){
 int i;if(functos)for(i=lvartos-1;i>=call_stack[functos-1];i--)if(!strcmp(local_var_stack[i].var_name,s))return &local_var_stack[i];
 for(i=0;i<gvar_index;i++)if(!strcmp(global_vars[i].var_name,s))return &global_vars[i];return 0;
}
static I find_var(char *s){struct var_type *v=lookupvar(s);if(!v)sntx_err(NOT_VAR);return v->value;}
static int is_var(char *s){return lookupvar(s)!=0;}
static char *find_func(char *s){int i;for(i=0;i<func_index;i++)if(!strcmp(s,func_table[i].func_name))return func_table[i].loc;return 0;}
static void putname(char*d){if(token_type!=IDENTIFIER || strlen(token)>ID_LEN)sntx_err(TOKLONG);strcpy(d,token);}
static void decl_global(void){B type;get_token();type=tok;do{struct var_type*v;if(gvar_index>=NUM_GLOBAL_VARS)sntx_err(RESOURCE);v=&global_vars[gvar_index++];get_token();putname(v->var_name);v->var_type=type;v->value=0;get_token();}while(*token==',');if(*token!=';')sntx_err(SEMI_EXPECTED);}
static void decl_local(void){B t;get_token();t=tok;do{struct var_type*v;if(lvartos>=NUM_LOCAL_VARS)sntx_err(TOO_MANY_LVARS);v=&local_var_stack[lvartos++];get_token();putname(v->var_name);v->var_type=t;v->value=0;get_token();}while(*token==',');if(*token!=';')sntx_err(SEMI_EXPECTED);}
static void par(B c){get_token();if(*token!=c)sntx_err(PAREN_EXPECTED);}
static void find_eob(void){U d=1;get_token();if(*token!='{')sntx_err(UNBAL_BRACES);while(d){get_token();if(tok==FINISHED)sntx_err(UNBAL_BRACES);if(token_type==BLOCK){if(*token=='{')d++;else d--;}}}
static void get_params(void){int i=lvartos-1,base=call_stack[functos-1];get_token();if(*token!=')')for(;;){struct var_type *v;if(i<base)sntx_err(PARAM_ERR);if(tok!=INT&&tok!=CHAR)sntx_err(TYPE_EXPECTED);v=&local_var_stack[i--];v->var_type=tok;get_token();putname(v->var_name);get_token();if(*token!=',')break;get_token();}if(*token!=')'||i!=base-1)sntx_err(PARAM_ERR);}
static void prescan(void){
 U brace=0;char nm[ID_LEN+1];B t;char *save;
 for(;;){get_token();if(tok==FINISHED)break;if(token_type==BLOCK){if(*token=='{')brace++;else if(brace)brace--;else sntx_err(UNBAL_BRACES);continue;}if(brace)continue;
 t=tok;if(t==INT||t==CHAR){save=prog;get_token();putname(nm);get_token();if(*token!='('){prog=save-(t==INT?3:4);decl_global();continue;}}
 else {if(token_type!=IDENTIFIER)sntx_err(SYNTAX);putname(nm);par('(');}
 if(func_index>=NUM_FUNC)sntx_err(RESOURCE);if(find_func(nm))sntx_err(SYNTAX);func_table[func_index].loc=prog;strcpy(func_table[func_index++].func_name,nm);
 do{get_token();if(tok==FINISHED)sntx_err(PAREN_EXPECTED);}while(*token!=')');
 }if(brace)sntx_err(UNBAL_BRACES);
}
static char *const fns[]={"getche","putch","puts","print","getnum"};
static int internal_func(char*s){B i;for(i=0;i<5;i++)if(!strcmp(s,fns[i]))return i;return -1;}
static I inputnum(void){I val=0;B neg=0,n=0;char c;do{c=lc_get();if(c=='\n'||c=='\r')break;if(!n&&c=='-')neg=1;else if(c>='0'&&c<='9')val=(I)((U)val*10+(c-'0'));else sntx_err(SYNTAX);n++;}while(n<79);return neg?-val:val;}
