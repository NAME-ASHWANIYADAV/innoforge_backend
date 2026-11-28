# The Final Five — selection record

The factory produced **9 accepted candidates** for the 5 required slots; 7
survived the full forge (2 were rejected by the forge's own gates — LOW_KILL
and LEAKY_SPEC — and are ledgered). The five submitted tasks were selected
from the 7 finishers by pre-stated criteria, in order:

1. **Mutation evidence** — kill rate and executable-mutant count (how hard the
   blind tests actually police the implementation);
2. **Feature-test depth** — number of blind fail-to-pass tests;
3. **Thematic spread** — five distinct behavioral territories, beyond the
   automatic pairwise-distinctness gate;
4. **Implementation substance** — gold-patch size as a proxy for task depth.

Every certificate number below is execution-produced and auditor-recomputed.

## Selected

| Task | Feature (new module) | LOC | Blind F2P | Mutation kill | Mutants | Determinism | Harbor matrix |
|------|----------------------|----:|----------:|--------------:|--------:|------------:|---------------|
| click-clr-012 | `parse_duration("1h30m")` → seconds (duration.py) | 92 | 10 | 0.84 | 25 | 30/30 | lint 0 · nop 0.0 · oracle 1.0 |
| click-clr-018 | `parse_envvar_mapping()` declarations parser (envvar.py) | 86 | 10 | 0.80 | 5 | 30/30 | lint 0 · nop 0.0 · oracle 1.0 |
| click-clr-017 | `redact_mapping()` sensitive-key masking (masking.py) | 50 | 8 | 1.00 | 5 | 30/30 | lint 0 · nop 0.0 · oracle 1.0 |
| click-clr-005 | `redact()` pattern masking in text (redact.py) | 32 | 9 | 0.78 | 9 | 30/30 | lint 0 · nop 0.0 · oracle 1.0 |
| click-clr-007 | `quote_command()` shell-safe display (shelling.py) | 32 | 8 | 1.00 | 4 | 30/30 | lint 0 · nop 0.0 · oracle 1.0 |

Totals: 43 blind fail-to-pass tests, 292 LOC of reference implementation,
48 executable mutants, 150 determinism runs — all green, all certificated.

Pairwise distinctness across ALL candidates (not just the five): max Jaccard
**0.125** against the 0.30 ceiling (`runs/portfolio/click-distinctness.json`).
The closest pair in the set (redact / redact_mapping) shares a theme name but
not behavior: string-pattern masking vs mapping-key masking, disjoint
interfaces, disjoint test identifiers.

## Spares (fully validated, not submitted)

| Task | Feature | Why not selected |
|------|---------|------------------|
| click-clr-011 | `slugify_command()` (45 LOC, 5 F2P) | weakest mutation kill of the finishers (0.67) |
| click-clr-015 | `validate_choice()` (16 LOC, 6 F2P) | smallest surface (2 executable mutants) |

Both carry complete certificates and perfect Harbor matrices; they ship in the
repository as proof of surplus capacity.

## Rejected at forge (the gates working)

| Task | Reason |
|------|--------|
| click-clr-010 | LOW_KILL — its 5 blind tests let too many mutants survive |
| click-clr-013 | LEAKY_SPEC — instruction overlapped implementation n-grams |

A factory that publishes its rejections alongside its selections is the point:
the certificate is only meaningful because failing it is possible — and
documented.
