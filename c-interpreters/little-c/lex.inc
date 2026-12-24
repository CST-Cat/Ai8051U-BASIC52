/*
 * Little C lexer, adapted from Herbert Schildt's "Building Your Own
 * C Interpreter", August 1989, parser.c (original in upstream/).
 * Original token categories, keyword lookup and relation encodings kept.
 * Port changes: bounded buffers and decimal int16 spans, exact pushback,
 * LF/CRLF handling and repeated, NUL-bounded block-comment skipping.
 * Included by the single interpreter translation unit.
 */
static char *tokstart;

int iswhite(char c)
{
    return c==' ' || c=='\t';
}

int isdelim(char c)
{
    return c==0 || c=='\r' || c=='\n' || iswhite(c) ||
           strchr("!;,+-<>'\"/*%^=(){}",c)!=0;
}

static int lc_alpha(char c)
{
    return c=='_' || (c>='a' && c<='z') || (c>='A' && c<='Z');
}

static int lc_digit(char c)
{
    return c>='0' && c<='9';
}

/* Original Little C treats identifiers and keyword spellings as lowercase. */
int look_up(char *s)
{
    unsigned char i,j;
    char *p=s;
    while(*p) {
        if(*p>='A'&&*p<='Z') *p=(char)(*p+'a'-'A');
        ++p;
    }
    for(i=0;table[i].command[0];++i) {
        j=0;
        while(s[j] && s[j]==table[i].command[j]) ++j;
        if(!s[j] && !table[i].command[j]) return table[i].tok;
    }
    return 0;
}

int get_token(void)
{
    char c,op;
    unsigned char n=0,d;
    unsigned int val;
    token_type=0; tok=0; token[0]=0;
    /* source is the NUL-terminated bounded program buffer. Never skip
       over its terminator, even after an incomplete comment. */
    for(;;) {
        while(iswhite(*prog)||*prog=='\r'||*prog=='\n') ++prog;
        if(*prog!='/' || prog[1]!='*') break;
        prog+=2;
        while(*prog && !(*prog=='*' && prog[1]=='/')) ++prog;
        if(!*prog) sntx_err(SYNTAX);
        prog+=2;
    }
    tokstart=prog;
    c=*prog;
    if(!c) {
        tok=FINISHED;
        return token_type=DELIMITER;
    }
    if(c=='{' || c=='}') {
        token[0]=c; token[1]=0; ++prog;
        return token_type=BLOCK;
    }
    /* Schildt's interpreter represents doubled relations by the same
       internal operator byte twice; single < and > by one byte. */
    if(c=='<'||c=='>'||c=='='||c=='!') {
        if(prog[1]=='=') {
            op=c=='<'?LE:c=='>'?GE:c=='='?EQ:NE;
            token[0]=token[1]=op; token[2]=0; prog+=2;
            return token_type=DELIMITER;
        }
        if(c=='!') sntx_err(SYNTAX);
        token[0]=c=='<'?LT:c=='>'?GT:'=';
        token[1]=0; ++prog;
        return token_type=DELIMITER;
    }
    if(strchr("+-*^/%;(),'",c)) {
        token[0]=c; token[1]=0; ++prog;
        return token_type=DELIMITER;
    }
    if(c=='"') {
        ++prog;
        while(*prog && *prog!='"' && *prog!='\r' && *prog!='\n') {
            if(n==sizeof(token)-1) sntx_err(SYNTAX);
            token[n++]=*prog++;
        }
        if(*prog!='"') sntx_err(QUOTE_EXPECTED);
        ++prog; token[n]=0;
        return token_type=STRING;
    }
    if(lc_digit(c)) {
        /* Original grammar accepts decimal integral tokens. Accept all
           16-bit bit patterns; signed interpretation and unary minus are
           handled by the expression evaluator. Reject out-of-range input
           before the 16-bit accumulator could wrap. */
        val=0;
        while(lc_digit(*prog)) {
            if(n==sizeof(token)-1) sntx_err(SYNTAX);
            d=(unsigned char)(*prog-'0');
            if(val>6553u || (val==6553u && d>5)) sntx_err(SYNTAX);
            val=val*10u+d;
            token[n++]=*prog++;
        }
        if(!isdelim(*prog)) sntx_err(SYNTAX);
        token[n]=0;
        return token_type=NUMBER;
    }
    if(lc_alpha(c)) {
        while(lc_alpha(*prog)||lc_digit(*prog)) {
            if(n==ID_LEN-1 || n==sizeof(token)-1) sntx_err(SYNTAX);
            token[n++]=*prog++;
        }
        if(!isdelim(*prog)) sntx_err(SYNTAX);
        token[n]=0;
        tok=look_up(token);
        return token_type=tok?KEYWORD:IDENTIFIER;
    }
    /* In the original an unfamiliar punctuation byte was not consumed,
       leaving the interpreter at the same address on every call. */
    sntx_err(SYNTAX);
    return token_type=DELIMITER; /* unreachable after sntx_err() */
}

void putback(void)
{
    /* token bytes may be normalized, or omit enclosing quotes. Only
       the actual source start correctly restores every token kind. */
    prog=tokstart;
}
