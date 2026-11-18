"""Pure target validation, independent of the flight state machine and ROS."""
from math import isfinite, dist


def tracking_healthy(state, received, now, timeout=0.6):
    return state=='TRACKING' and isfinite(received) and isfinite(now) and 0<=now-received<=timeout


class TargetFilter:
    def __init__(self, confidence=0.7, confirmations=3, max_age=0.5, lost_after=0.6, max_jump=0.75):
        if not all(isfinite(v) for v in (confidence,max_age,lost_after,max_jump)) or not 0<=confidence<=1 or min(max_age,lost_after,max_jump)<=0:
            raise ValueError('invalid visual filter thresholds')
        if not isinstance(confirmations,int) or isinstance(confirmations,bool) or confirmations<1: raise ValueError('confirmations must be positive integer')
        self.confidence=confidence; self.confirmations=confirmations; self.max_age=max_age
        self.lost_after=lost_after; self.max_jump=max_jump
        self.track=None; self.count=0; self.last=None; self.last_stamp=None; self.received=None
        self.reason='no detection'; self.accepted=0; self.rejected=0

    def reject(self, reason):
        self.reason=reason; self.rejected+=1; return False

    def update(self, p, frame, stamp, clock, receipt, confidence, track, tracking):
        if tracking != 1:
            self.count=0; self.received=None; return self.reject('not tracking')
        if frame!='map': return self.reject('frame')
        if not isinstance(p,(tuple,list)) or len(p)!=3: return self.reject('shape')
        try:
            if not all(isfinite(v) for v in (*p,stamp,clock,receipt,confidence)): return self.reject('nonfinite')
        except TypeError: return self.reject('non-numeric')
        if not 0<=clock-stamp<=self.max_age: return self.reject('timestamp age')
        if self.last_stamp is not None and stamp<=self.last_stamp: return self.reject('nonmonotonic timestamp')
        if not self.confidence<=confidence<=1: return self.reject('confidence')
        if len(p)!=3 or abs(p[0])>15 or abs(p[1])>15 or not 0.2<=p[2]<=8: return self.reject('envelope')
        if self.track==track and self.last is not None and dist(p,self.last)>self.max_jump: return self.reject('position jump')
        if self.track!=track or self.received is None or receipt-self.received>self.lost_after:
            self.count=0
        self.track=track; self.last=tuple(p); self.last_stamp=stamp; self.received=receipt; self.count+=1
        self.reason='confirmed' if self.count>=self.confirmations else 'confirming'
        if self.count>=self.confirmations: self.accepted+=1; return True
        return False

    def state(self, now):
        if self.received is None or not 0<=now-self.received<=self.lost_after: return 'LOST'
        return 'TRACKING' if self.count>=self.confirmations else 'CONFIRMING'
