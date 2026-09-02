"""Tenants — the fleets that run on this platform, and the plans they buy.

A tenant is one licensed Ghanaian delivery company. It brings its own riders,
its own courier licence, its own customers and its own money; we supply the
software and hold none of those things. Everything operational in the database
hangs off a tenant (see :mod:`app.core.tenancy`); these two tables and
``alembic_version`` are the only ones that do not.
"""
