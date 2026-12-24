static X char line[512];static U used,lineused;static B dropline,wascr;
static void prompt(void){say("lc> ");}
void lc_banner(void){say("Little C 1989 / Ai8051U 0.1");cr();prompt();}
static void run(void){int why;char *m;functos=func_index=gvar_index=lvartos=returning=0;steps=0;prog=p_buf;ret_value=0;
 why=setjmp(e_buf);if(why==1)return;if(!why){prescan();m=find_func("main");if(!m)sntx_err(FUNC_UNDEF);prog=m-1;strcpy(token,"main");dispatch();}
 say("=> ");number(ret_value);cr();}
static void process(void){if(dropline){say("error: input line over 511 bytes");cr();}
 else if(!strcmp(line,":help")){say("Little C 1989 / Ai8051U: :new :list :run :help; enter program lines, then :run.");cr();}
 else if(!strcmp(line,":new")){used=0;source[0]=0;}
 else if(!strcmp(line,":list")){say(source);cr();}
 else if(!strcmp(line,":run"))run();
 else if(line[0]==':'){say("error: unknown command");cr();}
 else if(lineused){if(used+lineused+2>sizeof(source)){say("error: source full");cr();}else{memcpy(source+used,line,lineused);used+=lineused;source[used++]='\n';source[used]=0;}}
 lineused=0;dropline=0;prompt();}
void lc_line(char ch){if(ch=='\n'&&wascr){wascr=0;return;}wascr=ch=='\r';if(ch=='\r'||ch=='\n'){line[lineused]=0;process();return;}if(ch==8||ch==127){if(lineused)lineused--;return;}if(ch<32&&ch!='\t')return;if(lineused>=sizeof(line)-1){dropline=1;return;}line[lineused++]=ch;}
