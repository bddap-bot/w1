# Order the W1 board

One order at [cart.jlcpcb.com/quote](https://cart.jlcpcb.com/quote), from three files in [hardware/fab](hardware/fab). Nothing needs editing first. Sign in before starting, so the uploads stay with the order.

On the day, run `python3 hardware/stock.py`. It must end in `all 54 order codes in stock for 15 boards`.

## 1. Board

Upload **[W1-fab.zip](hardware/fab/W1-fab.zip)**. The preview shows a 39.6 × 34 mm board held by five tabs in a 72 × 72 mm frame. Set these and leave everything else alone.

| Option | Choose |
| --- | --- |
| Layers, Dimensions, PCB Qty | 4, 72 × 72 mm, 5. The page reads the first two from the file |
| Delivery Format | **Single PCB**. The frame is part of the one design |
| PCB Thickness | **0.8 mm**. The page starts at 1.6 |
| PCB Color, Silkscreen | Green, White |
| Surface Finish, Gold Thickness | **ENIG**, 1 U". The page starts at HASL |
| Outer Copper Weight, Inner Copper Weight | 1 oz, 0.5 oz |
| Min via hole size/diameter | **0.2mm/(0.3/0.35mm)**. The page starts at 0.3mm. The lands here are 0.45, wider than the option's name, which is allowed. This choice also sets a better board material and a four-wire test. The three add $38 |
| Via Covering | Leave it at Plugged, which is free here |
| Mark on PCB | Remove Mark |
| Confirm Production file | Yes, and tick **Do not confirm automatically**, or the file is released after 48 hours without you. Adds $1.05 |
| PCB Build Time | The one marked free with assembly, 3 days. It appears once assembly is on. The rush costs $66 and may save no full day |

If the page insists that the frame makes it a panel, choose *Panel by customer*, 1 × 1. That adds $20 to $25 and changes nothing else.

## 2. Assembly

Switch on **PCB Assembly**.

| Option | Choose |
| --- | --- |
| PCBA Type | **Standard** |
| Assembly Side | **Both Sides**. The page starts at Top Side |
| PCBA Qty | **2** under Custom Qty, the minimum, or 5, cheaper per board. See the prices below |
| Edge Rails/Fiducials | **Added by Customer**. The other choice adds two rails the board does not need |
| Confirm Parts Placement | **Yes**, and tick **Do not confirm automatically**. This is a second approval, separate from the production file's, and lapses after 72 hours otherwise |
| Bake Components, Depanel boards & edge rail before delivery, Conformal Coating, Function test | No |

Press Next, then upload **[W1-BOM.csv](hardware/fab/W1-BOM.csv)** and **[W1-CPL.csv](hardware/fab/W1-CPL.csv)**. Every one of the 54 rows must match its C number and be selected. Stop if a row shows a shortage or a substitute.

## 3. Check the preview

Compare both faces with **[W1-assembly.pdf](hardware/fab/W1-assembly.pdf)**, where red marks pin 1, a cathode or the battery's + terminal. On the board a white dot marks pin 1 and a white bar marks a cathode. Where the placement file and the board's marks disagree, the house [follows the marks](https://jlcpcb.com/help/article/pcb-assembly-faqs-part-2). Small parts without a first pin can face either way. Look at these.

| Part | Must show |
| --- | --- |
| U1 | Every pad on its land, the antenna end flush with the board edge nearest J4, pad 1 at its dot. The file gives the middle of its pads, 2 mm from the middle of its body |
| U2 to U21, MK1, Q2 to Q8, D1 to D3, D12 | Pin 1 at its dot |
| D4 to D8, D13, D14 | The cathode at the white bar |
| D9 to D11 | The lens facing out over the board edge, the cathode at the white bar |
| J1, J2, J3, J4 | USB and debug mouths facing out over their edges, the battery socket's mouth facing the light edge, the display socket's mouth facing the slot |
| MK1 | Its hole over the board's hole |
| SW1 to SW4 | The plungers out over the edge. They have no dot and would also solder the wrong way round, so reject any that points inward |

Turn or move a part that differs in the preview. Either way, paste this in the **PCB Remark** box: *Top is the display side. Mid X and Mid Y are the middle of each part's pads, not of its body. Pin 1 goes at the silkscreen dot and a diode's cathode at the silkscreen bar, as drawn in W1-assembly.pdf. SW1 to SW4: plungers point out over the board edge. D9 to D11: lenses face out over the edge. J1 and J4: openings face out over the edge. J2: opening faces D9 to D11. J3: opening faces the slot. Please check the paste openings of J3, U2 and U5 against your stencil thickness, and plug every 0.20 via. Each via's hole is at least 0.35 from every mask opening.* The house sends its own placement picture before building. Check it the same way and reply, because nothing is built until you do.

## 4. Ship and pay

Choose **UPS Express Saver (DDP)**, the cheapest carrier offered for this value. Duty is paid at checkout.

| US$, 1 January 2027 | 2 assembled | 5 assembled |
| --- | ---: | ---: |
| Boards, parts and assembly | 348 | 478 |
| Freight | 26 | 26 |
| US duty, 37.5% | 131 | 179 |
| **Delivered** | **504** | **683** |
| **Each assembled board** | **252** | **137** |

[price.csv](hardware/fab/price.csv) has every line, its source and the working days. The bare board and freight come from the house's calculator, assembly from its [fee table](https://jlcpcb.com/help/article/pcb-assembly-price), parts from its live prices and duty from its [US rate table](https://jlcpcb.com/help/article/us-tariff-policy-faq). The calculator prices assembly only after an upload, so its total replaces this one. First orders are offered coupons of $15 to $20.

The smallest order is [5 bare boards](https://cart.jlcpcb.com/quote) with [2 of them assembled](https://jlcpcb.com/capabilities/pcb-assembly-capabilities). The rest arrive bare.

**Time.** 3 to 4 working days for the boards, [4 or more](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) for assembly and 2 to 4 in transit, so about two to three weeks with reviews and weekends.

## 5. When it arrives

1. Cut the five tabs with flush cutters close to the frame, so the board does not bend. Nip the stubs off along their holes, file them flush and brush off the dust.
2. Load the bootloader over J4 with a US$12 [Raspberry Pi Debug Probe](https://www.raspberrypi.com/products/debug-probe/) and the cable in its box, powered over USB. It takes two commands and no soldering. Install the board test first and run it once the display and pack are in. [Load the firmware](firmware/README.md#install-on-a-board) has the commands, which also repair a damaged bootloader.
3. Work through [Measure first](VALIDATION.md#measure-first) on the first board, in its order. Its first four steps come before the display and the pack go in.
4. Assemble it with the [case guide](case/README.md). Do not leave out the heat pad over U4. Through it the charger knows the pack's temperature.

Buy the probe, [display](https://www.digikey.com/en/products/detail/sharp-microelectronics/LS013B7DH03/5300387), [pack](https://www.adafruit.com/product/1570) and case parts while the boards are made. None of them comes from the assembly house.
