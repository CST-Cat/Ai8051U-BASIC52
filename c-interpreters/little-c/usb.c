#include "stc.h"
#include "stc32_stc8_usb.h"
#include "usb_reinit.h"
extern INTERRUPT(usb_isr,USB_VECTOR);
extern void lc_banner(void);
extern void lc_line(char);
static __xdata unsigned char tx[64],tn,rp,rn;
static void flushusb(void){unsigned char i;if(!tn)return;tx[0]=tn;for(i=tn+1;i<64;i++)tx[i]=0;USB_SendData(tx,64);tn=0;}
void lc_out(char c){tx[++tn]=(unsigned char)c;if(tn==63)flushusb();}
static unsigned char getch(void){
 for(;;){if(!bUsbOutReady)continue;if(!rp){rn=UsbOutBuffer[0];if(!rn||rn>63){usb_OUT_done();continue;}rp=1;}
 {unsigned char c=UsbOutBuffer[rp++];if(rp>rn){rp=0;usb_OUT_done();}return c;}}
}
char lc_get(void){flushusb();return (char)getch();}
void main(void){unsigned char c;usb_start_recoverable();c=getch();lc_banner();flushusb();if(c!='\r'&&c!='\n'&&c!=' ')lc_line(c);
 for(;;){c=getch();lc_line(c);flushusb();}}
