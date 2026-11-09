# OG brand asset skill contract fixture

## Brand-asset pass:

The pending marker is `/workspace/.grok/og-pending`. Treat a marker older than 10 minutes as stale.

Never wait_tasks; never get_task_output for the background brand task. The parent workflow continues without waiting.

Run the local self-check:

`node scripts/brand-check.mjs --game --root /workspace`

Use the atomic hand-over helper for the generated card:

`node scripts/write-atomic.mjs .grok/og.jpg.tmp public/og.jpg`

## Other checks

The actual user-local skill may contain additional guidance. This tracked fixture pins only the CLI and marker contract required by repository tests.
