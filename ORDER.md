# Order the W1 board

One order at [cart.jlcpcb.com/quote](https://cart.jlcpcb.com/quote), from three files in [hardware/fab](hardware/fab). Nothing needs editing first. Sign in before starting, so the uploads stay with the order.

On the day, run `python3 hardware/stock.py`. It must end in `all 49 order codes in stock for 15 boards`.

## 1. Board

Upload **[W1-fab.zip](hardware/fab/W1-fab.zip)**. The preview shows a 45.7 × 34 mm board held by five tabs in a 72 × 72 mm frame. Set these and leave everything else alone.

| Option | Choose |
| --- | --- |
| Layers, dimensions, quantity | 4, 72 × 72 mm, 5 |
| Delivery format | **Single PCB**. The frame is part of the one design |
| Thickness, colour, legend | **0.8 mm**, green, white |
| Surface finish | **ENIG**, 1 U" |
| Outer and inner copper | 1 oz, 0.5 oz |
| Via covering | Tented |
| Mark on PCB | Remove mark |
| Confirm production file | Yes |
| Build time | The one marked free with assembly, 3 days. Skip the rush, which costs $66 for a day |

If the page insists that the frame makes it a panel, choose *Panel by customer*, 1 × 1. That adds $20 to $25 and changes nothing else.

## 2. Assembly

Switch on **PCB Assembly**.

| Option | Choose |
| --- | --- |
| PCBA type, side | **Standard**, **both sides** |
| Quantity | **2**, the minimum, or 5, cheaper per board. See the prices below |
| Edge rails and fiducials | Added by customer |
| Confirm parts placement | **Yes**, and do not confirm automatically. The build then waits for your reply |
| Bake components, depanel, conformal coating, function test | No |

Press Next, then upload **[W1-BOM.csv](hardware/fab/W1-BOM.csv)** and **[W1-CPL.csv](hardware/fab/W1-CPL.csv)**. Every one of the 49 rows must match its C number and be selected. Stop if a row shows a shortage or a substitute.

## 3. Check the preview

Compare both faces with **[W1-assembly.pdf](hardware/fab/W1-assembly.pdf)**, where red marks pin 1, a cathode or the battery's + terminal. On the board a white dot marks pin 1 and a white bar marks a cathode. Where the placement file and the board's marks disagree, the house [follows the marks](https://jlcpcb.com/help/article/pcb-assembly-faqs-part-2). Small parts without a first pin can face either way. Look at these.

| Part | Must show |
| --- | --- |
| U1 | The radio's antenna end flush with the board edge nearest J4, pad 1 at its dot |
| U2 to U14, MK1, Q2 to Q7, D1 to D3, D12 | Pin 1 at its dot |
| D4 to D7, D13 to D15 | The cathode band at the white bar |
| D8 to D11 | The lens facing out over the board edge, the cathode at the white bar |
| J1, J2, J3, J4 | USB and debug mouths facing out over their edges, the battery socket's mouth facing the light edge, the display latch on its pads |
| MK1 | Its hole over the board's hole |
| SW1 to SW4 | The plungers out over the edge. They have no dot and would also solder the wrong way round, so reject any that points inward |

Turn or move a part that differs in the preview. Either way, paste this in the remark box: *Top is the display side. Pin 1 goes at the silkscreen dot and a diode's cathode at the silkscreen bar, as drawn in W1-assembly.pdf. SW1 to SW4: plungers point out over the board edge. D8 to D11: lenses face out over the edge. J1 and J4: openings face out over the edge. J2: opening faces D8 to D11.* The house sends its own placement picture before building. Check it the same way and reply, because nothing is built until you do.

## 4. Ship and pay

Choose **UPS Express Saver (DDP)**, the cheapest carrier offered for this value. Duty is paid at checkout.

| US$, 1 January 2027 | 2 assembled | 5 assembled |
| --- | ---: | ---: |
| Boards, parts and assembly | 298 | 424 |
| Freight | 26 | 26 |
| US duty, 37.5% | 112 | 159 |
| **Delivered** | **435** | **609** |
| **Each assembled board** | **218** | **122** |

[price.csv](hardware/fab/price.csv) has every line and its source. The bare board and freight come from the house's calculator, assembly from its [fee table](https://jlcpcb.com/help/article/pcb-assembly-price), parts from its live prices and duty from its [US rate table](https://jlcpcb.com/help/article/us-tariff-policy-faq). The calculator prices assembly only after an upload, so its total replaces this one. First orders are offered coupons of $15 to $20.

The smallest order is [5 bare boards](https://cart.jlcpcb.com/quote) with [2 of them assembled](https://jlcpcb.com/capabilities/pcb-assembly-capabilities). The rest arrive bare.

**Time.** 3 to 4 working days for the boards, [4 or more](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) for assembly and 2 to 4 in transit, so about two to three weeks with reviews and weekends.

## 5. When it arrives

1. Snap the board out of its frame at the five tabs, bending each tab away from the parts. File the stubs flush and brush off the dust.
2. Plug in the display and the pack. The [case guide](case/README.md) shows how.
3. Load the bootloader over J4 with a US$12 [Raspberry Pi Debug Probe](https://www.raspberrypi.com/products/debug-probe/) and the cable in its box. It takes two commands and no soldering. Use the board test first. [Load the firmware](firmware/README.md#install-on-a-board) has the commands, which also repair a damaged bootloader.

Buy the probe, [display](https://www.digikey.com/en/products/detail/sharp-microelectronics/LS013B7DH03/5300387), [pack](https://www.adafruit.com/product/1570) and case parts while the boards are made. None of them comes from the assembly house.
