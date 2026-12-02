"""Velocity setpoint plan for the offboard leg, as a pure function of time.

The pattern is a square flown with NED velocity setpoints. Velocity (not
position) setpoints are deliberate: a companion that freezes while still
streaming its last velocity setpoint makes the vehicle fly away, which is the
hazard the frozen-companion scenario exists to show.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class VelocitySetpoint:
    north_m_s: float
    east_m_s: float
    down_m_s: float
    yaw_deg: float


@dataclass(frozen=True)
class SquarePlan:
    side_m: float = 10.0
    speed_m_s: float = 2.0

    @property
    def leg_s(self) -> float:
        return self.side_m / self.speed_m_s

    @property
    def duration_s(self) -> float:
        return 4 * self.leg_s

    def at(self, t_s: float) -> VelocitySetpoint:
        """Setpoint at t_s seconds into the offboard leg; zero velocity after the end."""
        if t_s < 0 or t_s >= self.duration_s:
            return VelocitySetpoint(0.0, 0.0, 0.0, 0.0)
        leg = int(t_s // self.leg_s)
        north, east, yaw = [
            (self.speed_m_s, 0.0, 0.0),
            (0.0, self.speed_m_s, 90.0),
            (-self.speed_m_s, 0.0, 180.0),
            (0.0, -self.speed_m_s, 270.0),
        ][leg]
        return VelocitySetpoint(north, east, 0.0, yaw)
