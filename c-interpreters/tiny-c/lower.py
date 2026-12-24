"""Offline *static* 8080-to-MCS51 lowering of Gibson's tc.asm. No runtime instruction decoder.
Fixed direct branch addresses; dynamic return dispatch only at source-stack return sites.
Original translator code; historical upstream source supplied separately. Data and code remain distinct on the 8051."""
from pathlib import Path
import re,hashlib,subprocess
R=Path(__file__).resolve().parent; out=R/'out';out.mkdir(exist_ok=True)
src=(R/'upstream/tc.asm').read_text().splitlines()
def strip(s):
    q=0
    for i,c in enumerate(s):
        if c=="'":q^=1
        if c==';' and not q:return s[:i]
    return s
sym={};defer=[];ins=[];addr=0
def val(s,a):
    s=re.sub(r"'([^'])'",lambda m:str(ord(m[1])),s).upper().replace('$',str(a))
    s=re.sub(r'\b([0-9][0-9A-F]*)H\b',lambda m:str(int(m[1],16)),s)
    s=re.sub(r'\b[A-Z][A-Z0-9_]*\b',lambda m:str(sym[m[0]]),s)
    assert re.fullmatch(r'[-0-9 +*/()]+',s),s
    return eval(s.replace('/','//'),{'__builtins__':{}},{})
size3='JMP JZ JNZ JC JNC JM JP CALL CZ CNZ CM LXI SHLD LHLD STA LDA'.split()
size2='MVI CPI ORI SBI SUI ADI'.split()
for l in src:
    m=re.match(r'^(\S+)?\s+(\w+)\s*(.*)',strip(l).rstrip())
    if not m:continue
    lab,op,arg=m[1],m[2].upper(),m[3].strip()
    if op=='ORG':addr=val(arg,addr)
    if lab:sym[lab]=addr
    if op=='EQU':
        if lab=='EFREE':sym[lab]=0x6400
        elif lab=='LCFIX':sym[lab]=0 # historical ASM tool uppercased char constants; Python retains lower case
        else:
            try:sym[lab]=val(arg,addr)
            except KeyError:defer.append((lab,arg,addr))
        continue
    if op=='ORG':continue
    sz=3 if op in size3 else 2 if op in size2+['DW'] else val(arg,addr) if op=='DS' else 1
    ins.append((addr,op,arg,sz));addr+=sz
for n,e,a in defer:sym[n]=val(e,a)
org=sym['TCORG'];end=sym['TCEND'];assert end==addr and org==0x600
image=bytearray(end-org);native={}
def h(v):return '0%04XH'%(v&65535)
def b(v):return '#'+h(v&255)
def lab(a):return 'L%04X'%a
a=[];emit=a.append
def S(s):a.extend(s.split('|'))
def rd(r):
    if r=='M':S('MOV DPL,rl|MOV DPH,rh|MOVX A,@DPTR')
    else:emit('MOV A,r'+r)
def wr(r):
    if r=='M':S('MOV DPL,rl|MOV DPH,rh|LCALL wguard|MOVX @DPTR,A')
    else:emit('MOV r'+r+',A')
def pair(r):
    return {'b':['rc','rb'],'d':['re','rd'],'h':['rl','rh'],'psw':['flags','ra']}[r]
def loadp(r):
    l,i=pair(r);S('MOV DPL,'+l+'|MOV DPH,'+i)
def storep(r):
    l,i=pair(r);S('MOV '+l+',DPL|MOV '+i+',DPH')
def cpu(a0,op,arg):
    n=val(arg,a0)&65535 if op in size3 and op!='LXI' or op in ['CPI','ADI','SUI','SBI','ORI'] else 0
    def memn():
        emit('MOV DPTR,#'+h(n))
    def flag(carry=True):
        if carry:emit('MOV flagc,C')
        emit('LCALL setzs')
    def call(tgt,ret):
        S('MOV t0,'+b(ret)+'|MOV t1,'+b(ret>>8)+'|LCALL vpush|LJMP '+tgt)
    ar=arg.lower();ep='E%04X'%a0
    if op in ['JMP','CALL','RET','JNZ','JNC','JZ','JC','JM','JP','CM','CZ','CNZ','RC','RZ','RNC','RNZ','RM','RP']:
        cond=op[1:]; dest='vret' if op.startswith('R') else lab(n)
        if op not in ['CALL','RET','JMP']:
            inv={'Z':'JNB flagz','NZ':'JB flagz','C':'JNB flagc','NC':'JB flagc','M':'JNB flagsign','P':'JB flagsign'}[cond]
            emit(inv+','+ep)
        if op.startswith('C'):call(dest,a0+3)
        else:emit('LJMP '+dest)
        if op not in ['CALL','RET','JMP']:emit(ep+':')
    elif op=='LXI':
        r,k=ar.split(',');n=val(k,a0);l,i=pair(r);S('MOV '+l+','+b(n)+'|MOV '+i+','+b(n>>8))
    elif op=='MVI':
        r,k=arg.split(',',1);emit('MOV A,'+b(val(k,a0)));wr('M' if r=='M' else r.lower())
    elif op=='MOV':
        to,fr=ar.split(',');rd(fr.upper() if fr=='m' else fr);wr(to.upper() if to=='m' else to)
    elif op in ['LHLD','SHLD','STA','LDA']:
        memn()
        if op=='LHLD':S('MOVX A,@DPTR|MOV rl,A|INC DPTR|MOVX A,@DPTR|MOV rh,A')
        if op=='SHLD':S('MOV A,rl|MOVX @DPTR,A|INC DPTR|MOV A,rh|MOVX @DPTR,A')
        if op=='LDA':S('MOVX A,@DPTR|MOV ra,A')
        if op=='STA':S('MOV A,ra|MOVX @DPTR,A')
    elif op in ['LDAX','STAX']:
        loadp(ar);S('MOVX A,@DPTR|MOV ra,A' if op=='LDAX' else 'MOV A,ra|LCALL wguard|MOVX @DPTR,A')
    elif op in ['INX','DCX']:
        x,y=pair(ar);k=1 if op=='INX' else 255
        S('MOV A,'+x+'|ADD A,'+b(k)+'|MOV '+x+',A|MOV A,'+y+'|ADDC A,'+b(0 if k==1 else 255)+'|MOV '+y+',A')
    elif op=='XCHG':S('MOV A,rd|XCH A,rh|MOV rd,A|MOV A,re|XCH A,rl|MOV re,A')
    elif op=='DAD':
        x,y=pair(ar);S('MOV A,rl|ADD A,'+x+'|MOV rl,A|MOV A,rh|ADDC A,'+y+'|MOV rh,A|MOV flagc,C')
    elif op in ['PUSH','POP']:
        x,y=pair(ar);S(('MOV t0,'+x+'|MOV t1,'+y+'|LCALL vpush') if op=='PUSH' else 'LCALL vpop|MOV '+x+',t0|MOV '+y+',t1')
    elif op=='XTHL':S('LCALL vpop|MOV A,t0|XCH A,rl|MOV t0,A|MOV A,t1|XCH A,rh|MOV t1,A|LCALL vpush')
    elif op=='SPHL':S('MOV sl,rl|MOV sh,rh')
    elif op=='CMA':S('MOV A,ra|CPL A|MOV ra,A')
    elif op in ['CMC','STC']:emit(('CPL' if op=='CMC' else 'SETB')+' flagc')
    elif op in ['RLC','RRC','RAR','RAL']:
        S('MOV A,ra|MOV C,flagc')
        if op=='RLC':emit('MOV C,ACC.7')
        if op=='RRC':emit('MOV C,ACC.0')
        S(('RLC' if op in ['RAL','RLC'] else 'RRC')+' A|MOV flagc,C|MOV ra,A')
    elif op in ['INR','DCR']:
        rr=ar if ar!='m' else 'M';rd(rr);emit(('INC' if op=='INR' else 'DEC')+' A');wr(rr); flag(False)
    elif op in ['CMP','CPI','XRA','ORA','ORI','SUB','SBB','ADD','ADC','SUI','SBI','ADI']:
        if op in ['CPI','ORI','SUI','SBI','ADI']:emit('MOV tmp,'+b(n))
        else:rd(ar if ar!='m' else 'M');emit('MOV tmp,A')
        emit('MOV A,ra');emit('MOV C,flagc' if op in ['SBB','SBI','ADC'] else 'CLR C')
        emit({'CMP':'SUBB','CPI':'SUBB','XRA':'XRL','ORA':'ORL','ORI':'ORL','SUB':'SUBB','SBB':'SUBB','ADD':'ADD','ADC':'ADDC','SUI':'SUBB','SBI':'SUBB','ADI':'ADD'}[op]+' A,tmp')
        if op not in ['CMP','CPI']:emit('MOV ra,A')
        flag()
    elif op=='NOP':emit('NOP')
    else:raise ValueError((a0,op,arg))
for ad,op,arg,sz in ins:
    if op in ['DB','DW']:
        n=val(arg,ad)%(256**sz);image[ad-org:ad-org+sz]=n.to_bytes(sz,'little');continue
    if op=='DS':continue
    native[ad]=lab(ad);a.append(lab(ad)+':')
    # Historical decimal routine loses the sign for -32768; avoid applying its signed divide to 0x8000.
    if ad==sym['ITOA']:
        S('MOV A,rd|CJNE A,#080H,notmin|MOV A,re|JNZ notmin')
        loadp('h')
        for ch in '-32768':S('MOV A,'+b(ord(ch))+'|LCALL wguard|MOVX @DPTR,A|INC DPTR')
        storep('h');S('MOV rd,#0|MOV re,#0|LJMP vret|notmin:')
    if ad in [sym['MC3'],sym['MC4'],sym['MC5'],sym['MC6']]:emit('LJMP '+lab(sym['MCESET']));continue
    if ad==sym['WARM']:emit('LJMP finished');continue
    if ad==sym['MC10']:emit('LJMP fault');continue
    if ad==sym['LOGO']:emit('LJMP vret');continue
    cpu(ad,op,arg)

exec((R/'engine_tail.py').read_text())
