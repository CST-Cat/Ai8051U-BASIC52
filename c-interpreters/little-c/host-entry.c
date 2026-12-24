/* Same-source development check. No hardware access. */
#include <stdio.h>
#include <stdlib.h>
void lc_banner(void);void lc_line(char);void lc_out(char c){putchar((unsigned char)c);}char lc_get(void){int c=getchar();if(c==EOF)exit(2);return (char)c;}int main(void){int c;lc_banner();while((c=getchar())!=EOF)lc_line(c);return 0;}
