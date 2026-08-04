"""Rider disputes: a sender's formal complaint about the rider on a delivery.

A sender can open a dispute against the rider who handled one of their
deliveries — the package arrived damaged, went missing, the rider was rude, and
so on. Disputes are triaged by an operator in the admin console, who can resolve
or dismiss them and, when warranted, ban the rider from the platform.

The sender-facing surface lives in :mod:`app.modules.disputes.router`; the
operator-facing reads/writes are exposed through the admin console
(:mod:`app.modules.admin.router`) reusing this module's service.
"""
