#include "stc.h"
#include "stc32_stc8_usb.h"
#include "usb_reinit.h"
extern INTERRUPT(usb_isr,USB_VECTOR);
/* Host/legacy bridge mailbox kept outside BASIC's RAM. */
__xdata __at (0x72fc) unsigned char io_byte;
static __xdata unsigned char consume_pos;
static __xdata unsigned char reply_byte;
static __xdata unsigned char stage;
#ifdef BASIC_HID
static __xdata unsigned char hid_out[64];
static __xdata unsigned char rx_count;
static __xdata unsigned char i;
#endif
#ifdef BASIC_HID
/* Raw 64-byte vendor HID reports; byte 0 is payload length, 1..63. */
static void normalise_rx(void) {
    if (!bUsbOutReady) return;
    if (consume_pos==0) {
        rx_count=UsbOutBuffer[0];
        if (rx_count==0 || rx_count>63) { usb_OUT_done();return; }
        consume_pos=1;
    }
    if (consume_pos>rx_count) {consume_pos=0;rx_count=0;usb_OUT_done();}
}
void br_ready(void) {normalise_rx();io_byte=bUsbOutReady && consume_pos>0 && consume_pos<=rx_count;}
void br_get(void) {
    do { normalise_rx(); } while(!bUsbOutReady || consume_pos==0);
    io_byte=UsbOutBuffer[consume_pos++];normalise_rx();
}
void br_put(void) {
    hid_out[0]=1;hid_out[1]=io_byte;
    for(i=2;i<64;i++)hid_out[i]=0;
    USB_SendData(hid_out,64);
}
#else
static void normalise_rx(void) {
    if (bUsbOutReady && consume_pos >= OutNumber) { consume_pos=0; usb_OUT_done(); }
}
void br_ready(void) { normalise_rx(); io_byte = bUsbOutReady && consume_pos < OutNumber; }
void br_get(void) {
    normalise_rx();
    while (!bUsbOutReady || consume_pos >= OutNumber) normalise_rx();
    io_byte=UsbOutBuffer[consume_pos++]; normalise_rx();
}
void br_put(void) { reply_byte=io_byte; USB_SendData(&reply_byte,1); }
#endif
void main(void) {
    usb_start_recoverable();
    /* Wait for actual host data; SDK state is not required for polling. */
    /* The original BASIC-52 waits for a SPACE to determine the UART rate.
       Preserve the interactive start gesture, without hardware auto-baud. */
    do {
        br_get();
        stage=io_byte;
        io_byte='U'; br_put();
        io_byte='S'; br_put();
        io_byte='B'; br_put();
        io_byte='>'; br_put();
    } while(stage!=' ' && stage!='\r' && stage!='\n');
    __asm
        ljmp 0x3000
    __endasm;
}
