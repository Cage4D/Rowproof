# Selection rule

Written and committed before the October 2026 file was opened, so the comparison could not be chosen for its result.

- **Source:** US Bureau of Transportation Statistics, Reporting Carrier On-Time Performance, October 2026. This was the latest month published on 19 December 2026.
- **Groups:** the two reporting carriers with the most scheduled flights that month.
- **Strata:** origin airports where each of the two carriers has at least 100 counted flights. Rank them by the two carriers' combined counted flights and keep the first eight.
- **Counted flights:** flights with an arrival-delay indicator (`ArrDel15` is 0 or 1). Cancelled and diverted flights have no indicator and are left out.
- **Event:** the flight arrived 15 minutes or more late (`ArrDel15` is 1).
- **Result:** published whatever it shows, including no reversal.
