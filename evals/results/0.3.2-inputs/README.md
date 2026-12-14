# Can a passing test be forgotten?

All six deterministic protocols passed against the public checkout fixture. Each creates a disposable repository, invokes the shipped parser and checks the resulting selection or application. No agent calls were made. These constructed sequences measure journal behavior, not field defect rates or agent quality.

| Protocol | Challenge | Control |
| --- | --- | --- |
| A | A guard that only handles −1 and 0 misses the declared baseline −2 | The complete guard applies |
| B | A later reduction drops support for a previously passing recheck on −2 | The correct selection remains applicable |
| C | Switching back to −1 cannot erase a failure on −2 | A different input is not labeled flaky and a repair passes |
| D | Inject a timeout at the process boundary for −2, then restore the normal runner | The real retry fails on −2 and the repair passes |
| E | Change the declared input after approval | Live export and apply resume only with fresh evidence |
| F | Offer zero or one remaining check against a four-check plan | Four remaining checks are sufficient |

Run `python3 -B evals/experiments/verified_inputs.py` at the repository root and compare with [the recorded output](control.txt). See [the protocols](../../../tests/test_diet.py) and [runner](../../experiments/verified_inputs.py). The timeout injection tests scheduling independently of machine speed. It does not measure operating system process cleanup.
