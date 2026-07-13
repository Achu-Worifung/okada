"""Simulated marketplace participants.

The backend's nouns are ``rider`` and ``sender`` (``UserRole`` in
app/modules/enums.py), and the unit of work is a *delivery*, not a ride. The
classes follow the backend so field names line up; ``DriverAgent`` and
``CustomerAgent`` are aliases for anyone reaching for the ride-hailing vocabulary.
"""
from simulator.agents.base import Agent
from simulator.agents.rider import RiderAgent
from simulator.agents.sender import SenderAgent

DriverAgent = RiderAgent
CustomerAgent = SenderAgent

__all__ = ["Agent", "RiderAgent", "SenderAgent", "DriverAgent", "CustomerAgent"]
