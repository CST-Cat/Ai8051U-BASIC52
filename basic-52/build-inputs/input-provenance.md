# Historical build inputs — not flashable releases

These four byte-pinned inputs were already present in the historical port. They are kept solely to reproduce the board-native USB bridge and patched CLOCK release images. **Do not rename them to HEX/BIN or flash them.** The pre-CLOCK ROM omits host-idle time because the earlier USB SDK path masked ET0. The bridge and hook fragments by themselves are not complete MCU programs.

| Input | SHA-256 | Use |
|---|---|---|
| v1.2a-pre-clock-rom.input | 0e9f543294f0e5d7781c387dde8545750aeb39f01b50e1f73445df956ffc784d | Fixed legacy ROM/USB byte baseline; only consumed by patching and the negative-control test |
| usb-hooks-ihex.input | af622c8c31c4e98832a3fcb29d952c1952e0b1338ae03b9fc857d9361f341c2f | Original USB hook address records |
| usb-bridge-ihex.input | 9fd9d1fc9d35b36a730a51dca5a603c39036d71e8f6e55af4cb3cdea57ddc99e | Known USB SDK address records |
| usb-bridge-map.input | 8f0f8de2506294e867b880c9e55f386f9b4c63784873f0c49acce45efa2c7e86 | Symbol map for relocation |

Their bytes are unchanged. The former pre-clock BASIC HEX is not shipped: V1.2a's builder derives the historical Intel HEX records in memory from the pinned ROM input and verifies the exact original CRLF digest. No baseline HEX is written by that build or its negative-control test.

For historical provenance, the original [Dan Karmann BASIC V1.2a ROM](https://www.dos4ever.com/8031board/version_1p2_hex.HEX) and the [official STC USB SDK](https://www.stcai.com/khs) are separate upstream materials. The historical merge / startup / memory patch scripts remain under src/ so the baseline generation can be inspected, but their old outputs are not release firmware and are ignored by Git. The obsolete merged BIN and old combined HEX are absent from the current Git tree.

Only the four [CLOCK-corrected release targets](../release-manifest.json) are supported for installation. Use [the verified-build guide](../getting-started.md).
