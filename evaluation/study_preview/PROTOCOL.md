# Browser reliability and time to checked wording

This is automated regression evidence. No claim about human speed, satisfaction or headcount follows. The [original Chrome run](browser-checks.json) has no per-task timing. New runs keep their own timestamps, builds and results.

## Checks set before collection

Run against the compiled client and actual local API in structured mode, with a temporary data directory, no provider key and a zero call budget. One fresh browser context per case, with no typed delays, user agent overrides or application cache seeding. Save browser version, actual language, screen configuration and input method. Browser engines use a Mac host. Narrow windows with touch enabled are emulation, including the WebKit runs. No physical devices are tested.

Use Chrome, Firefox and WebKit at 1440×900, 820×1180 and 390×844. Run each of five preview paths once in every configuration. Insert the supplied CSV, download and re-enter it, refresh mid-task, truncate then restore the CSV, and type comma decimals. The preview picks task order. Each session has both exercises, one programmatic calculation from displayed counts and one Rowproof check. The calculation is a test oracle. It does not time someone using a calculator. Regrade both posted forms against the study key and verify that clearing the preview leaves no saved study records. A truncated paste must block investigation until repaired. A refresh must resume the same task and clear unsent input. These are checks of the study form, including its supplied-table restriction.

Separately run two public product workflows per configuration. Start the airline sample from the home page, check both pooled rates and the five contrary airport results, set equal mix, recheck a sourced sentence, and verify evidence. Import the synthetic campaign, check the constant five-point difference, submit an impossible 21/20 count, require a cell-specific rejection, repair it to 4/20 in place, and check that the universal conclusion disappears. These test the actual editor outside the preview.

## Counting and timing

Count each scheduled case once. Preserve failures, identify any rerun, and leave absent measurements empty. The complete matrix contains 45 previews and 18 product checks. These repeat four tables, not 63 independent inputs. Measure elapsed wall time with the runner's monotonic clock. The airline time starts immediately before navigation and ends when the rechecked copy contains the source and subgroup finding and the copy control is enabled. Browser launch is excluded. The preview check interval begins immediately before activating Investigate and ends when the sourced result appears. Include automation and rendering overhead. Use median and nearest-rank p95 among successful cases only. The nine airline timings are descriptive. Do not extrapolate these loopback times to production or report human savings.

## Collection change after the first attempt

[The first attempt](first-attempt.txt) ran all 21 paths per browser on one disposable server. The last Firefox workflow hit the network request limit at the feedback screen. The subsequent grouped-report request returned HTTP 429 and the collector exited before WebKit. The log records 41 completed browser checks, 1 failure and 21 unrun cases. It has no final grading or isolation confirmation for the whole batch.

For the separately reported retest, start a new disposable server and browser process for each engine and width. Preserve a partial report after each completed batch. Keep the same three engines, three widths, seven paths, assertions and production rate limit. No automatic case retries. This isolates correctness checks from repeated traffic on one address. A crowded shared network can still hit the limit. The retest cannot establish throughput.
