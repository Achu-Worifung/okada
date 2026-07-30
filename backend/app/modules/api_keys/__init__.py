"""Partner API: API-key authentication and outbound delivery webhooks.

Lets external businesses book and track deliveries programmatically (server to
server) with an API key, instead of the phone-OTP + JWT flow the mobile app uses.
Each key is tied to a partner *service-account* :class:`~app.modules.users.models.User`,
so the whole delivery aggregate is reused unchanged, owner-scoped by ``sender_id``.
"""
