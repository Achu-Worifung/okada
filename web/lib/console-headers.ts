/**
 * Headers the middleware sets for the console's server components.
 *
 * Separate from `middleware.ts` because the middleware runs on the edge
 * runtime and importing a layout's module graph into it would be a mistake
 * waiting to happen; separate from `lib/console-session.ts` because that is
 * client code. This file is two strings and no logic on purpose.
 */

/** The fleet a console request is for, resolved from the hostname. */
export const TENANT_HEADER = "x-tenant-slug";

/**
 * "This page is for somebody who is not signed in, so do not frame it."
 *
 * A layout cannot see the request's path — it renders for many of them — and
 * the console layout needs to know whether to wrap its child in the shell.
 * Wrapping the login page would show an account menu and a nav to a person who
 * has no account loaded and nowhere to navigate to.
 */
export const CONSOLE_UNFRAMED_HEADER = "x-console-unframed";
