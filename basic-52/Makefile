PYTHON ?= python3
USB_LIB ?= USB_CDC_SDCC
USB_FLAGS ?=
.PHONY: all verified baseline test test-baseline
all: verified
verified:
	$(PYTHON) -B build_verified.py
# Historical baseline reconstruction only. Output is not eligible for flashing.
baseline:
	mkdir -p build
	sdcc -mmcs51 --model-large --code-loc 0x8000 --code-size 0x8000 --iram-size 256 --xram-loc 0x7400 --xram-size 0xc00 -Ivendor -Lvendor -l$(USB_LIB) $(USB_FLAGS) -o build/usb_bridge.ihx src/usb_bridge.c
	$(PYTHON) src/make_hooks.py
	sdas8051 -los build/hooks.rel build/hooks.asm
	sdld -i build/hooks.ihx build/hooks.rel
	$(PYTHON) src/merge.py
test: verified
	$(PYTHON) -B ports/test_clock_variants.py
test-baseline: baseline
	$(PYTHON) src/sim_test.py
	$(PYTHON) src/sim_bridge_test.py
