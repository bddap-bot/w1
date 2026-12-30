"""Rear optical drivers and switched sensor supply. Coordinates viewed through the LCD, +Y at twelve."""


def drivers(put, passive, buffer):
    # VSOP38338, component side mirrored then rotated so pin 7 faces D1.
    # No centre land on the manufacturer's proposed PCB pattern.
    put('U16', 'VSOP38338', (2,2),
        [(.975,.75-.5*i,.65,.35) for i in range(4)] +
        [(-.975,-.75+.5*i,.65,.35) for i in range(4)])
    passive('C42',-8.40,10.30,'R')
    passive('R36',-8.05,11.65,'L')

    # SOT883B. Mirror about X=0, then rotate to point the drain up or down.
    def switch(ref,x,y,direction):
        put(ref,'SOT883B',(.6,1),
            [(direction*a,direction*b,w,h) for a,b,w,h in
             [(.225,-.35,.25,.4),(-.225,-.35,.25,.4),(0,.35,.7,.4)]],
            (x,y),mask=.05,paste_inset=[(0,.05),(0,.05),(.05,.05)],
            rotation=0 if direction == 1 else 180)

    switch('Q3',12.55,11.39,1)
    switch('Q4',-6.70,11.96,1)
    passive('R38',14.00,11.58,'R')
    passive('R39',-3.30,11.95,'R')
    passive('R40',14.00,10.73,'R')
    passive('R41',-5.15,11.95,'R')

    # TI DBV0006A. Viewed through the board, input is upper right.
    def load_switch(ref,x,y):
        put(ref,'DBV0006A',(3,3),
            [(1.30,y,1.1,.6) for y in (.95,0,-.95)] +
            [(-1.30,y,1.1,.6) for y in (-.95,0,.95)],(x,y),radius=1/12)

    load_switch('U8',15.49,2.25)
    passive('C27',17.90,2.93,'D')
    passive('C28',13.86,4.47,'L',True)
    passive('C26',13.07,1.34,'D')
    passive('R29',17.90,1.02,'D')
    switch('Q5',15.50,6.36,-1)
    switch('Q6',17.25,6.36,-1)
    passive('R49',15.58,4.82,'D')
    passive('R50',17.45,4.82,'D')
    passive('R51',15.50,7.86,'U')
    passive('R52',17.25,7.86,'U')

    load_switch('U15',4.92,3.10)
    passive('C41',7.30,3.84,'D')
    passive('C40',2.52,2.23,'D')
    passive('R35',7.30,1.94,'D')
    put('U14','DCK0006A',(2.1,2.0),
        [(1.1,y,.90,.4) for y in (.65,0,-.65)] +
        [(-1.1,y,.90,.4) for y in (-.65,0,.65)],(4.30,-.46),radius=.125)
    passive('C39',2.21,-.52,'D')
    passive('R37',5.1,-2.00,'R')
    passive('R34',3.07,-2.00,'R')
    passive('R33',3.05,.99,'R')
    passive('R32',5.11,.99,'R')
    buffer('U13',7.76,-1.26)
    passive('R31',6.95,-2.92,'R')
    passive('C38',8.52,.24,'L')
