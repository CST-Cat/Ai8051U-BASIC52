#ifndef CLOCK_AUDIT_H
#define CLOCK_AUDIT_H
/* Independent native hardware monitor: not a guest language function. */
volatile __xdata unsigned int diag_ticks;
static __xdata unsigned int diag_period;
static unsigned char diag_div;
void diag_t0(void) __interrupt(1) __naked {
 __asm
 push acc
 push psw
 push 0xe3
 mov 0xe3,#0
 push dpl
 push dph
 clr 0x8d
 mov dptr,#_diag_ticks
 movx a,@dptr
 inc a
 movx @dptr,a
 jnz 00001$
 inc dptr
 movx a,@dptr
 inc a
 movx @dptr,a
00001$:
 pop dph
 pop dpl
 pop 0xe3
 pop psw
 pop acc
 reti
 __endasm;
}
static void diag_init(void) {
 unsigned char page=P_SW2;
 EA=0; ET0=0; TR0=0; TF0=0;
 P_SW2|=0x80; diag_div=CLKDIV; TM0PS=0; P_SW2=page;
 AUXR &= (unsigned char)~0x80;  /* 12T timer, STC mode 0 16-bit auto reload */
 TMOD &= 0xf0;
 if(diag_div==2) { TH0=0xdf; TL0=0x73; diag_period=8333; }
 else { TH0=0xbe; TL0=0xe5; diag_period=16667; }
 diag_ticks=0; ET0=1; TR0=1; EA=1;
}
static unsigned char diag_match(void) {
 return UsbOutBuffer[1]=='C'&&UsbOutBuffer[2]=='L'&&UsbOutBuffer[3]=='K'&&UsbOutBuffer[4]=='1';
}
static void diag_reply(void) {
 unsigned char i,page=P_SW2,div,flags=IE,tc=TCON;
 unsigned int snap;
 for(i=0;i<64;i++)tx[i]=0;
 ET0=0; snap=diag_ticks; ET0=(flags&2)!=0;
 P_SW2|=0x80; div=CLKDIV; P_SW2=page;
 /* Reserved zero-length report. Ordinary guest text remains unchanged. */
 tx[1]='C'; tx[2]='L'; tx[3]='K'; tx[4]='1'; tx[5]=div;
 tx[6]=(unsigned char)snap; tx[7]=(unsigned char)(snap>>8);
 tx[8]=(unsigned char)diag_period; tx[9]=(unsigned char)(diag_period>>8);
 tx[10]=flags; tx[11]=tc; tx[12]=AUXR; tx[13]=TMOD; tx[14]=diag_div;
 USB_SendData(tx,64);tn=0;
}
#endif
