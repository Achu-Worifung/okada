"""Admin console surface.

A read-heavy operations view over the whole platform — live orders, driver
onboarding, and headline metrics — plus the few write actions an operator needs
(approve/reject a driver's documents, cancel a stuck order). Everything here is
guarded by the shared ``X-Admin-Key`` secret (:data:`AdminGuard`), the same gate
the rider-verification and partner-key admin endpoints already use, so there is
never an accidentally-open admin surface.
"""
