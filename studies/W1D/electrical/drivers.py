"""Optical drivers and switched sensor supply. Coordinates viewed through the LCD, +Y at twelve."""


def drivers(put, passive, buffer):
    # VSOP38338, component side mirrored then rotated so pin 7 faces D1.
    # No centre land on the manufacturer's proposed PCB pattern.
    put('U16', 'VSOP38338', (2,2),
        [(.975,.75-.5*i,.65,.35) for i in range(4)] +
        [(-.975,-.75+.5*i,.65,.35) for i in range(4)])
    passive('C42',-8.40,12.30,'R')
    passive('R36',-8.05,13.65,'L')

    # SOT883B. Mirror about X=0, then rotate to point the drain up or down.
    def switch(ref,x,y,direction):
        put(ref,'SOT883B',(.65,1.05),
            [(direction*a,direction*b,w,h) for a,b,w,h in
             [(.225,-.35,.25,.4),(-.225,-.35,.25,.4),(0,.35,.7,.4)]],
            (x,y),mask=.05,paste_inset=[(0,.05),(0,.05),(.05,.05)],
            rotation=0 if direction == 1 else 180)

    # Cell sense uses the same land pattern for both FET polarities.
    switch('Q1',3.27,-10.07,1)
    switch('Q2',4.33,-10.07,-1)
    # Vishay 28950, IPC-7351 reflow for TNPW0402. G/Y/X = .40/.55/.60.
    for ref,x,sign in [('R21',5.64,-1),('R22',9.10,1),('R23',1.31,-1),('R25',-3.52,-1),
                       ('R24',-1.80,-1)]:
        put(ref,'TNPW0402',(1.05,.55),[(sign*u,0,.55,.6) for u in (-.475,.475)],
            (x,-10.12),rotation=0 if sign>0 else 180)
    put('C22','C1005_X7R',(1.05,.55),[(x,0,.4,.55) for x in (.4,-.4)],
        (-.25,-10.12),radius=.125,rotation=180)

    switch('Q3',12.255,13.40,1)
    switch('Q4',-6.70,13.96,1)
    passive('R38',13.735,13.08,'D')
    passive('R39',-3.30,13.95,'R')
    passive('R40',13.035,13.08,'D')
    passive('R41',-5.15,13.95,'R')

    # TI DBV0006A. Viewed through the board, input is upper right.
    def load_switch(ref, at=None):
        put(ref,'DBV0006A',(3,3.05),
            [(1.30,y,1.1,.6) for y in (.95,0,-.95)] +
            [(-1.30,y,1.1,.6) for y in (-.95,0,.95)],at,radius=1/12)

    load_switch('U8',(15.49,2.10))
    passive('C27',17.90,2.93,'D')
    passive('C28',13.69,4.580,'L',True)
    passive('C26',13.07,1.34,'D')
    passive('R29',17.90,1.02,'D')
    switch('Q5',15.63,5.36,-1)
    switch('Q6',17.25,5.36,-1)
    passive('R49',15.90,4.350,'L')
    passive('R50',17.66,4.285,'L')
    passive('R51',19.42,4.82,'R')
    passive('R52',19.42,5.67,'R')

    load_switch('U15')
    passive('C41')
    passive('C40',direction='U')
    passive('R35',direction='U')
    # Front, pin 1 at upper right. U13 and U14 have opposite pin 1
    # corners even though their footprint rotations are the same.
    put('U14','DCK0006A',(2.15,2.40),
        [(x,1.1,.4,.90) for x in (.65,0,-.65)] +
        [(x,-1.1,.4,.90) for x in (-.65,0,.65)],side='F',radius=.125,rotation=90)
    passive('C39',side='F')
    for ref in ('R37','R34','R33','R32'):
        passive(ref,direction='U',side='F')
    buffer('U13')
    passive('R31',side='F')
    passive('C38',side='F')
