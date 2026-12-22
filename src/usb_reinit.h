#ifndef BASIC_USB_REINIT_H
#define BASIC_USB_REINIT_H
/*
 * Ai8051U: ISP exits by software reset. Release USB bus state before attach.
 * Timer 0 operates in 12T mode; nominal tick is 1ms at 40MHz, 2ms at 20MHz.
 * Only runs before BASIC begins, and does not change the ISP option bytes.
 */
static void usb_wait_ms(unsigned int ms) {
    TR0=0;
    AUXR &= (unsigned char)~0x80;
    TMOD=(TMOD&0xf0)|1;
    while(ms--) {
        TF0=0;TH0=0xf2;TL0=0xfb;TR0=1;
        while(!TF0) {}
        TR0=0;
    }
    TF0=0;TMOD &= 0xf0;
}
static void usb_detach_and_wait(void) {
    EA=0;
    P_SW2 |= 0x80;
    IE2 &= (unsigned char)~0x80;
    USBCON=0;
    USBCLK=0;
    IRC48MCR=0;
    P3M1 |= 0x03;
    P3M0 &= (unsigned char)~0x03;
    usb_wait_ms(300);
}
static void usb_return_to_isp(void) {
    usb_detach_and_wait();
    IAP_CONTR=0x60;
    for(;;){}
}
static void usb_start_recoverable(void) {
    unsigned char attempt;
    unsigned int ms;
    P2M1=0;P2M0=0;P2=0xfd; /* entered C main */
    for(attempt=0;attempt<2;attempt++) {
        usb_detach_and_wait();
        P2=0xfb; /* completed detach and timer delay */
        /* Try the verified 40MHz setup, then a slower CPU clock. The USB
           clock still comes from its dedicated 48MHz oscillator. */
        CLKDIV=attempt?2:1;
        IRC48MCR=0x80;
        for(ms=0;ms<100 && !(IRC48MCR&1);ms++)usb_wait_ms(1);
        if(!(IRC48MCR&1))continue;
        P2=0xf7; /* 48MHz oscillator ready */
        set_usb_ispcmd("@STCISP#");
        set_usb_OUT_callback(0);
        set_usb_IN_callback(0);
        P2=0xef; /* entering vendor USB init */
        usb_init();
        P2=0xdf; /* vendor USB init returned */
        EA=1;
        for(ms=0;ms<5000;ms++) {
            if(DeviceState==DEVSTATE_CONFIGURED){P2=0xbf;return;}
            usb_wait_ms(1);
        }
    }
    /* Retain last diagnostic LED and leave the USB controller running.
       No automatic reboot, so the host can retry enumeration. */
    while(DeviceState!=DEVSTATE_CONFIGURED){}
    P2=0xbf;
}
#endif
