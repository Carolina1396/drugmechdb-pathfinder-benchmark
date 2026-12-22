# Sources and licensing

- **DrugMechDB**, SuLab: pinned commit `aef224217071216748740c10faeb6db8e3f15901`, https://github.com/SuLab/DrugMechDB/tree/aef224217071216748740c10faeb6db8e3f15901. Frozen source and provenance are under `inputs/source/`; its CC0 1.0 Universal dedication is preserved as `inputs/source/LICENSE`.
- **TestHarness**, TranslatorSRI: pinned commit `1e5f7268305fcb08e550b9f4c2153c2ad6e471af`, https://github.com/TranslatorSRI/TestHarness/tree/1e5f7268305fcb08e550b9f4c2153c2ad6e471af. Unmodified evaluator sources and their MIT license are preserved under `vendor/testharness/`. Offline replay compiles only their pure metric helpers. Live evaluation uses the full pinned upstream package.
- **Shepherd**, BioPack-team: https://github.com/BioPack-team/shepherd. Frozen service evidence comes from Shepherd CI ARAGORN and ARAX on December 21, 2026. Graph-source attribution remains in the full raw responses.

No blanket redistribution license is asserted for third-party knowledge-graph evidence. The included licenses apply to their respective sources. This package does not bundle the complete graph, server implementations, or model weights. Adapted benchmark orchestration is distinguished from original run code in `results/*/original-code/`; scientific outcomes and raw response contents are unchanged.
