"""Assumed quasi-static electrical model for offline sensitivity, NOT Gazebo coupling."""
import math

class Battery:
    def __init__(self, capacity_ah=4.0, cells=4, resistance_ohm=0.06, soc=1.0):
        if not all(math.isfinite(v) for v in (capacity_ah,cells,resistance_ohm,soc)) or capacity_ah<=0 or cells<1 or resistance_ohm<0 or not 0<=soc<=1:
            raise ValueError('invalid battery assumptions')
        self.capacity_ah=capacity_ah; self.cells=cells; self.resistance=resistance_ohm; self.soc=soc

    def step(self, current_a, dt_s):
        if not math.isfinite(current_a) or not math.isfinite(dt_s) or current_a<0 or dt_s<0: raise ValueError('invalid discharge')
        self.soc=max(0,self.soc-current_a*dt_s/(3600*self.capacity_ah))
        # Linear open circuit approximation; a measured discharge curve must replace this.
        return max(0,self.cells*(3.3+0.9*self.soc)-current_a*self.resistance)
