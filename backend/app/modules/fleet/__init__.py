"""Developer portal — self-serve partner accounts and API-key management.

An external business signs up here with an email and password, and manages its
own :class:`~app.modules.api_keys.models.ApiKey` credentials for the programmatic
Partner API (:mod:`app.modules.api_keys.partner_router`) without an operator
minting keys by hand.

Every account owns exactly one partner *service-account* ``User``, shared by all
of its keys — so rotating a key never orphans the deliveries booked with the old
one, and the whole account's history stays visible from one dashboard.
"""
