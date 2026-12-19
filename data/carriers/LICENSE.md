# Airline punctuality: permissions record

Counts derived from Reporting Carrier On-Time Performance, published by the US Bureau of Transportation Statistics. Works of the US federal government are not protected by copyright in the United States (17 U.S.C. § 105).

- What we ship: 32 counts in our own layout, not the source file.
- Retrieved: 19 December 2026. Source ZIP SHA-256: `7f876bd9087b402e9cb16cc9d91cca9a87f5b9f521ca60631512342e043b8b7a`.
- How they were chosen: [SELECTION.md](SELECTION.md), committed before the file was opened.
- How to rebuild them: `scripts/extract_carriers.py`. It counts all 623,037 flights with Python and again with DuckDB, and both must agree.
- The bureau may revise a month after publication. A revised file will have a different fingerprint.
- Neither airline nor the bureau endorses this project.
