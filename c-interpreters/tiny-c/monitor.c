/* Board front end to the historical native tiny-c engine. No host evaluation. */
#include "target.h"
typedef unsigned char U;
__data U regg[13]; __bit cf,zf,sf;
extern void outc(char);extern unsigned char inputio(void);
static __code const U ini[]={
#include "data.inc"
};
#define mem ((unsigned char __xdata*)0)
static __xdata char source[6144],line[161]; static unsigned int used;static unsigned char ln,overflow;
void putio(U b){outc(b);if(b==13)outc(10);}
static void msg(const char* p){while(*p)outc(*p++);}
static void native(void)__naked{__asm ljmp 0x3000 __endasm;}
static int eq(const char*x,const char*y){while(*x && *x==*y){x++;y++;}return *x==*y;}
static void image(void){unsigned int i,k;for(i=0x600;i<TC_TCEND;i++)mem[i]=0;
for(i=0;i<sizeof(ini);i+=3){k=ini[i]+((unsigned int)ini[i+1]<<8);mem[k]=ini[i+2];}}
/* Board-specific stdio and machine calls, supplied as tiny-c source, not desktop functions. */
static __code const char lib[]=
#include "stdio.inc"
;
static void execute(const char *cmd){unsigned int i,k=PROGRAM;image();
mem[k++]='[';while(*cmd)mem[k++]=*cmd++;mem[k++]=']';mem[k++]=13;
for(i=0;lib[i];i++)mem[k++]=lib[i];
for(i=0;i<used;i++)mem[k++]=source[i];mem[k++]=13;mem[k]=0;
i=0-k;mem[TC_PROGEND]=i;mem[TC_PROGEND+1]=i>>8;native();if(mem[TC_ERR]==100)msg("native range fault (100)");}
void ic_banner(void){msg("tiny-c 1978 / Gibson-Guthery 1.0 | Ai8051U native\r\n:help\r\ntc> ");}
void ic_line(char c){unsigned i;
if(c=='\n')return;
if(c!='\r'){if(c==8||c==127){if(ln)ln--;return;}if(ln<160)line[ln++]=c;else overflow=1;return;}
line[ln]=0;
if(overflow)msg("ERR: line exceeds 160 bytes");
else if(eq(line,":new")){used=0;msg("NEW");}
else if(eq(line,":list")){for(i=0;i<used;i++)putio(source[i]);}
else if(eq(line,":run"))execute("main()");
else if(eq(line,":help"))msg(":new | +source line | :list | :run main | expression as [statement]");
else if(line[0]=='+'){if(used+ln>=sizeof(source))msg("ERR: source exceeds 6143 bytes");else{for(i=1;i<ln;i++)source[used++]=line[i];source[used++]=13;msg("ADDED");}}
else if(ln)execute(line);
ln=overflow=0;msg("\r\ntc> ");
}
